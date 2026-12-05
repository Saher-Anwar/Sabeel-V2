#!/usr/bin/env bash
# Plans one env root against its real state with the CI plan role (pr.yml); writes dist/plan-<env>.md.
# Usage: TF_STATE_BUCKET=<bucket> scripts/tf_ci_plan.sh dev|staging|prod
set -euo pipefail

env="${1:?usage: scripts/tf_ci_plan.sh dev|staging|prod}"
: "${TF_STATE_BUCKET:?set TF_STATE_BUCKET}"
dir="infra/envs/$env"
key="envs/$env/terraform.tfstate"
vars=()
if [[ "$env" == dev ]]; then
  key="envs/dev/ci/terraform.tfstate" # a throwaway dev stack name; it is never applied
  vars=(-var name=ci -var "expires_at=$(date -u -d '+8 hours' +%Y-%m-%dT%H:%M:%SZ)")
fi

# Without the applied alarm addresses a plan would show their subscriptions as destroyed.
[[ "$env" != dev && -n "${ALARM_EMAILS:-}" ]] && export TF_VAR_alarm_emails="$ALARM_EMAILS"

mkdir -p dist
terraform -chdir="$dir" init -input=false -no-color -reconfigure \
  -backend-config="bucket=$TF_STATE_BUCKET" -backend-config="key=$key" >/dev/null
# The full plan stays out of the public log; the PR gets addresses and actions only.
terraform -chdir="$dir" plan -input=false -no-color -lock=false -out=tfplan "${vars[@]}" >"dist/plan-$env.log"
terraform -chdir="$dir" show -json tfplan >"dist/plan-$env.json"
uv run --frozen python -m scripts.tf_region_check "dist/plan-$env.json"
uv run --frozen python -m scripts.tf_plan_summary "dist/plan-$env.json" "$env" >"dist/plan-$env.md"
grep -m1 '^###' "dist/plan-$env.md"
