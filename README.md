# Sabeel backend

The backend of the Sabeel Center portal: payments through Stripe, enrolment, notifications. One Python package
(`app/`), one Lambda zip, five entrypoints (`api`, `worker`, `jobs`, `migrate`, `auth_triggers`).

The design in [`docs/proposed/`](docs/proposed/) is **binding** ([CLAUDE.md](CLAUDE.md)). Work is planned in
[`docs/build/backlog.md`](docs/build/backlog.md) (milestones M0 – M18) and tracked in
[`docs/build/progress.md`](docs/build/progress.md). This is milestone M0: the skeleton, the tooling and the CI.
There are no routes yet.

## Prerequisites

| Tool | Why | Check |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | Python 3.14, dependencies, running every tool | `uv --version` |
| Docker (with Compose and Buildx) | Postgres for the tests, the local stack, the zip build | `docker compose version` |
| make | The aliases below | `make --version` |
| Terraform, tflint | Only for `make tf` (the `infra/` tree is empty until M1) | `terraform version` |
| Stripe CLI | Optional: the local event listener | `stripe version` |

Python itself is installed by uv from `.python-version` (3.14).

## Set up

```bash
make sync                          # uv sync --frozen: the exact versions in uv.lock
uv run pre-commit install          # the same checks as CI, before each commit
cp .env.example .env               # git-ignored; only needed for the Stripe listener (below)
```

## Run it locally

```bash
make up        # postgres 18, api (uvicorn --reload on http://127.0.0.1:8000), worker
make down      # stop and delete the volumes
```

* The `api` and `worker` containers mount the source, so edits reload. `GET /openapi.json` answers on
  http://127.0.0.1:8000 (the first route, `/v1/health`, arrives in M3).
* **Stripe listener** (optional): put a key of *your personal Stripe sandbox* in `.env` as `STRIPE_API_KEY`
  (sandbox or test keys only, never a live key), then `COMPOSE_PROFILES=stripe-cli make up`. The listener
  starts only for `sk_test_…`/`rk_test_…` keys; for an organisation key of a sandbox also set
  `STRIPE_KEY_IS_SANDBOX=yes` in `.env` after checking in the dashboard that it is a sandbox key. Only the
  `stripe-cli` container receives the key; the app containers never do (ADR-14). It forwards thin events to the
  `api` and writes the signing secret to a volume. Whether `stripe listen` forwards organisation-level events is
  still open (06 OQ-B6).
* **AWS emulation** (optional): `COMPOSE_PROFILES=aws make up` adds a moto server (S3, SES, Secrets Manager) on port 5000.
  Tests do not need it: they use moto in-process.

To run the app on the host instead: `SABEEL_ENVIRONMENT=local SABEEL_NOTIFICATIONS_MODE=log SABEEL_DB_AUTH=password
uv run uvicorn --factory app.main:create_app --reload`.

> **The app refuses to start if any environment variable looks like a Stripe key** (`sk_…`, `rk_…`, `whsec_…`)
> and if any `SABEEL_*` variable is misspelled. If it aborts with *"environment values shaped like Stripe
> secrets"*, a key is exported in your shell: unset it for the shell that runs the app.

## Test it

```bash
make test                          # every level + the coverage gates of 07 §5
uv run pytest tests/unit           # one level (fast, no Docker)
uv run pytest -k t_arc_04          # one test by its Test ID
uv run pytest tests/integration -n 0 -p no:randomly   # when debugging order-dependent failures
```

The levels are the folders of `tests/` (07 §2): `unit`, `property`, `integration`, `contract`, `system`, `load`.
The level marker is applied from the folder. Tests carry their Test ID from 07 §4: either in the name
(`test_t_arc_01_…`) or as `@pytest.mark.tid("T-ARC-01")`; a test that names an id missing from 07 §4 fails.

* Integration tests start a real **PostgreSQL 18** with Testcontainers (never a mock, 07 T-2): one container per
  session, one database per test cloned from a template. Docker must be running.
* `HYPOTHESIS_PROFILE=nightly` runs the property tests with 1,000 examples.
* The `system` and `load` levels only hold smoke tests until M7 and M17.

## Check and build

```bash
make lint      # ruff, format check, mypy --strict on app/, import-linter, uv lock --check, openapi diff, gitleaks
make tf        # terraform fmt / validate, tflint, checkov
make build     # the arm64 Lambda zip + sha256 in dist/ (see below)
make ci        # all of the above, in the order of the PR pipeline
make format    # apply ruff fixes
```

**`make build` needs an arm64 builder.** The Lambda is arm64 (ADR-01) and the zip is built in the arm64 Lambda
base image. On an x86 machine that needs QEMU (`docker run --privileged --rm tonistiigi/binfmt --install arm64`,
once); without it the script stops with that hint. CI builds on an arm64 runner. To check the build recipe on x86
without emulation: `ALLOW_NON_ARM64=1 BUILD_PLATFORM=linux/amd64 scripts/build_zip.sh` writes
`dist/sabeel-lambda-UNOFFICIAL-amd64.zip`, which must never be deployed.

## Layout

```
app/            the package: api, workers, services, domain, repositories, db, adapters, observability (06 §1)
app/entrypoints one Lambda handler per file; wiring only
migrations/     Alembic (M2)
infra/          Terraform only (M1); layout fixed by 01 §10
tests/          unit, property, integration, contract, system, load; fakes, factories, oracles (07 §2)
scripts/        build_zip.sh and the developer tools; run as `python -m scripts.<name>`
docker/         dev image and the Lambda build image; docker-compose.yml at the root
docs/           current/ (the old system, reference), proposed/ (the binding design), build/ (plan and status)
```

Layers import one way only (domain ← repositories/db ← services ← api, workers ← bootstrap ← entrypoints), checked
by import-linter (`make lint`, T-ARC-01). The only module that may `import stripe` is `app/adapters/stripe/`.

## Working here

* Branch `milestone/<id>-<name>` (or `docs/<cr>-<name>` for a design change) from `main`; never push to `main`;
  merge by pull request. A change that needs to differ from the design starts as a change request in
  `docs/proposed/`.
* A task is done when its tests, `make lint` and the coverage gates pass.
* AWS: only the `default` profile, which is the **dev** account. Terraform `apply` and `destroy` run locally only
  in `infra/envs/dev`; staging and prod are changed by CI only (CR-3).
* No secrets in code, tests, fixtures, docs or commits (gitleaks runs in pre-commit and in CI).
