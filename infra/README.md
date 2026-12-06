# infra

Terraform only; the layout is fixed by [01 §10](../docs/proposed/01-architecture.md) and the design of the
environments by [CR-3](../docs/proposed/cr-3-environments.md).

```
global/bootstrap/            once per account (M1.1): state bucket, GitHub OIDC, CI roles + boundaries, guardrails, the VPC (CR-5)
global/org/                  payer-admin settings (cost-allocation tags); empty
envs/dev/                    one stack per developer in the dev account (CR-3 §2.1)
envs/{staging,prod}/         the legacy account (for now the dev account, CR-4); differences only in terraform.tfvars
modules/<module>/            small local modules, each with tests/*_unit_test.tftest.hcl
```

M1 built `network`, `kms_key`, `bucket`, `secrets`, `observability` (topics and budget) and `audit`. The other
module folders are filled by the milestones that need them.

## Rules

- `plan`, `apply` and `destroy` run on a workstation only for `envs/dev` (CLAUDE.md, CR-3 §2.2). Staging and
  prod are changed by CI only; the legacy account's bootstrap is applied once by the owner.
- Every role a deploy role creates carries the environment boundary `sabeel-boundary-<env>` (01 §8.1). The
  modules take `permissions_boundary_arn`; the env roots pass it.
- Secrets are created empty; values are written out-of-band with `PutSecretValue` (ADR-14).
- `prevent_destroy` cannot take a variable, so `kms_key` and `bucket` pick a protected or unprotected resource
  with `protect` (false only in dev). State buckets are always protected.

## Checks

| Command | What | Test IDs |
|---|---|---|
| `make tf` | `fmt`, `validate`, `terraform test` (mocked provider, no AWS), tflint, checkov | T-TF-01, T-TF-02, T-TF-04, T-NFR-11 |
| `make tf-boundaries` | renders the boundaries from a bootstrap plan and simulates them with `iam:SimulateCustomPolicy` (dev-account credentials; writes nothing) | T-TF-07 |
| `make tf-plan ENV=dev\|staging\|prod` | CI only (`pr.yml`, `ci-plan` role): plans against the real state, runs T-NFR-10, posts addresses and actions to the PR | T-NFR-10 |
| `uv run python -m scripts.tf_region_check plan.json` | every planned resource is in us-east-1, no replica or multi-Region key | T-NFR-10 |

checkov has no skip list: each skip sits in the resource it excuses, with the design decision behind it.

## Bootstrap an account (once)

The bootstrap's state goes into the bucket it creates, so the first apply uses local state and then migrates.

```bash
cd infra/global/bootstrap
printf 'terraform {\n  backend "local" {}\n}\n' > local_backend_override.tf   # git-ignored (*_override.tf)
terraform init
terraform plan -var environment=dev -out=tfplan   # legacy account: -var environment=legacy (the owner)
terraform apply tfplan
BUCKET=$(terraform output -raw state_bucket_name)  # read it while the local state is still the backend
rm local_backend_override.tf tfplan
terraform init -migrate-state -backend-config="bucket=$BUCKET"
```

The legacy account is bootstrapped from a fresh clone of `main`, so its state never mixes with the dev
account's `.terraform/` directory.

Dev account only: `TF_VAR_budget_alert_emails='["you@example.org"]'` adds e-mail alerts to the account budget.

## A dev stack

```bash
cd infra/envs/dev
terraform init -backend-config=backend.hcl -backend-config="key=envs/dev/<name>/terraform.tfstate"
terraform plan -var name=<name> -var expires_at=<UTC time, 8 h from now> -out=tfplan
terraform apply tfplan
terraform destroy -var name=<name> -var expires_at=<same value>
```

`<name>` is 2–12 lowercase letters. Names are `sabeel-dev-<name>-`, secrets `sabeel/dev/<name>/`.
