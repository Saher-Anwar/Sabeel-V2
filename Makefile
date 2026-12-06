# Thin aliases (06 §1): the same commands run locally, in pre-commit and in CI.
#   make lint | test | build | up | down      and: tf | ci | format | openapi | audit | help
.DEFAULT_GOAL := help
SHELL := /bin/bash

# A virtualenv activated in your shell is not the project's: uv would warn about it on every call.
unexport VIRTUAL_ENV

UV ?= uv
RUN := $(UV) run --frozen
GITLEAKS_IMAGE ?= ghcr.io/gitleaks/gitleaks:v8.30.1
# checkov and its dependency tree stay out of uv.lock; uvx runs it in an isolated, pinned environment.
CHECKOV_VERSION ?= 3.3.28
TFLINT_CONFIG := $(CURDIR)/infra/.tflint.hcl
# Folders that hold Terraform code, and those with `terraform test` files (tests/*.tftest.hcl).
TF_DIRS = $(shell find infra -name '*.tf' -not -path '*/.terraform/*' -printf '%h\n' 2>/dev/null | sort -u)
TF_TEST_DIRS = $(shell find infra -name '*.tftest.hcl' -not -path '*/.terraform/*' -printf '%h\n' 2>/dev/null | sed 's|/tests$$||' | sort -u)

.PHONY: help sync format lint secrets test coverage expand-contract tf tf-boundaries tf-plan build up down openapi audit ci clean

help: ## list the targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-10s %s\n", $$1, $$2}'

sync: ## install the pinned dependencies (uv sync --frozen)
	$(UV) sync --frozen

format: ## format and apply safe lint fixes
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

lint: secrets ## stage 1, static: ruff, format check, mypy, import-linter, lock check, openapi diff, gitleaks
	$(RUN) ruff check .
	$(RUN) ruff format --check .
	$(RUN) mypy
	$(RUN) lint-imports
	$(UV) lock --check
	$(RUN) python -m scripts.export_openapi --check

secrets: ## gitleaks over the committed git history (needs Docker; pre-commit covers staged files)
	docker run --rm -v "$(CURDIR):/repo" $(GITLEAKS_IMAGE) git /repo --no-banner --redact

test: ## stage 2: every pytest level (unit, property, integration, contract, system smoke, load smoke) + coverage gates
	$(RUN) coverage erase
	$(RUN) pytest --cov --cov-report=
	$(MAKE) coverage

# One `coverage report` per 07 §5 threshold (coverage.py has a single gate); see progress.md M0 notes.
coverage: ## coverage gates per package (07 §5)
	$(RUN) coverage report --include='app/domain/**' --fail-under=100
	$(RUN) coverage report --include='app/domain/payments/**,app/services/payments/**,app/adapters/stripe/**,app/services/_idempotent.py,app/workers/outbox.py' --fail-under=95
	$(RUN) coverage report --include='app/services/**,app/workers/**' --fail-under=90
	$(RUN) coverage report --include='app/api/**' --fail-under=90
	$(RUN) coverage report --include='app/db/**,app/repositories/**' --fail-under=90
	$(RUN) coverage report --include='app/entrypoints/auth_triggers.py' --fail-under=100
	$(RUN) coverage report --fail-under=92

# SEED=--seed adds the previous release's seed data once scripts/seed_local.py seeds anything.
SEED ?=
expand-contract: ## T-MIG-05: PREVIOUS=<git ref>'s integration tests on this release's schema (needs Docker)
	$(RUN) python -m scripts.expand_contract --previous "$(PREVIOUS)" $(SEED)

tf: ## stage 3, infra: fmt, validate, terraform test (mocked, no AWS), tflint, checkov (T-TF-01, T-TF-02, T-TF-04)
	terraform fmt -check -recursive infra
	@for dir in $(TF_DIRS); do \
	  echo "== validate $$dir"; \
	  terraform -chdir="$$dir" init -backend=false -input=false >/dev/null && terraform -chdir="$$dir" validate || exit 1; \
	done
	@for dir in $(TF_TEST_DIRS); do \
	  echo "== test $$dir"; \
	  terraform -chdir="$$dir" test -no-color || exit 1; \
	done
	tflint --init --config "$(TFLINT_CONFIG)"
	tflint --config "$(TFLINT_CONFIG)" --recursive
	uvx --python 3.13 --from checkov==$(CHECKOV_VERSION) checkov --config-file infra/.checkov.yaml

tf-boundaries: ## T-TF-07: simulate the deploy-role boundaries (needs dev-account AWS credentials; writes nothing)
	$(RUN) python -m scripts.tf_boundary_check --account dev
	$(RUN) python -m scripts.tf_boundary_check --account legacy

tf-plan: ## plan ENV=dev|staging|prod against its real state (CI plan role, pr.yml); needs TF_STATE_BUCKET
	scripts/tf_ci_plan.sh $(ENV)

build: ## stage 4: the Lambda zip in the arm64 container, with its sha256 (dist/)
	scripts/build_zip.sh

# The admin DSN is the compose superuser's (local only); db_setup is idempotent.
LOCAL_ADMIN_DSN := host=postgres user=sabeel password=sabeel dbname=sabeel
up: ## start the local stack: postgres, roles + migrations, api, worker (COMPOSE_PROFILES=stripe-cli,aws adds the optional services)
	docker compose up -d --build --wait postgres
	docker compose run --rm --no-deps --build -e DB_ADMIN_DSN="$(LOCAL_ADMIN_DSN)" api python -m scripts.db_setup
	docker compose up -d --build --wait

down: ## stop the local stack and delete its volumes
	docker compose down -v

openapi: ## regenerate openapi.json
	$(RUN) python -m scripts.export_openapi

audit: ## pip-audit over the runtime dependencies
	mkdir -p dist
	$(UV) export --frozen --no-emit-project --only-group runtime --format requirements-txt --output-file dist/runtime-requirements.txt
	$(RUN) pip-audit --requirement dist/runtime-requirements.txt --require-hashes --disable-pip

ci: lint tf test build ## everything the PR pipeline runs, in order

clean: ## remove build output and caches
	rm -rf dist .coverage .coverage.* htmlcov .mypy_cache .ruff_cache .pytest_cache .hypothesis
