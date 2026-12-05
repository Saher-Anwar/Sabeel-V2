#!/usr/bin/env bash
# PreToolUse guard for Bash commands. Enforces rules that static permission
# patterns cannot express (they cannot see the working directory or match
# flags anywhere in a command).
#
#   1. terraform apply/destroy only inside infra/terraform/envs/dev
#      (via cwd or -chdir=).
#   2. No AWS profile other than "default" (--profile X, --profile=X, AWS_PROFILE=X).
#   3. No force push (--force, -f, --force-with-lease, +refspec) and no push to main.
#
# Exit 2 blocks the call; stderr is shown to Claude.
set -euo pipefail

input="$(cat)"
cmd="$(jq -r '.tool_input.command // ""' <<<"$input")"
cwd="$(jq -r '.cwd // ""' <<<"$input")"
project="${CLAUDE_PROJECT_DIR:-$cwd}"
dev_dir="$(realpath -m "$project/infra/terraform/envs/dev")"

block() { echo "BLOCKED by .claude/hooks/guard-bash.sh: $*" >&2; exit 2; }

# --- 1. terraform apply / destroy -------------------------------------------
if grep -Eq '(^|[^[:alnum:]_-])terraform([[:space:]]+-[^[:space:]]+)*[[:space:]]+(apply|destroy)([[:space:]]|$)' <<<"$cmd"; then
  # Effective directory: -chdir= if given, else the last `cd X` in the command, else cwd.
  target="$cwd"
  cd_arg="$(grep -Eo '(^|[;&|[:space:]])cd[[:space:]]+[^;&|[:space:]]+' <<<"$cmd" | tail -n1 | awk '{print $NF}' || true)"
  [[ -n "$cd_arg" ]] && target="$(cd "$cwd" 2>/dev/null && realpath -m "$cd_arg")"
  chdir="$(grep -Eo -- '-chdir=[^[:space:]]+' <<<"$cmd" | tail -n1 | cut -d= -f2- || true)"
  [[ -n "$chdir" ]] && target="$(cd "$target" 2>/dev/null && realpath -m "$chdir")"
  target="$(realpath -m "$target")"
  [[ "$target" == "$dev_dir" ]] || block "terraform apply/destroy is only allowed in infra/terraform/envs/dev (resolved dir: $target). Plan elsewhere; staging/prod go through CI."
fi

# --- 2. AWS profiles ---------------------------------------------------------
while read -r p; do
  [[ -z "$p" ]] && continue
  [[ "$p" == "default" ]] || block "AWS profile '$p' is not allowed. Only the default (DEV) profile may be used."
done < <(grep -Eo -- '(--profile[= ]+|AWS_PROFILE=|AWS_DEFAULT_PROFILE=)["'\'']?[A-Za-z0-9_.-]+' <<<"$cmd" | sed -E 's/.*[= ]["'\'']?//' || true)

# --- 3. git push -------------------------------------------------------------
if grep -Eq '(^|[^[:alnum:]_-])git([[:space:]]+-[^[:space:]]+)*[[:space:]]+push([[:space:]]|$)' <<<"$cmd"; then
  push_args="$(grep -Eo 'push([[:space:]].*)?$' <<<"$cmd" | head -n1)"
  if grep -Eq -- '(^|[[:space:]])(--force(-with-lease)?(=[^[:space:]]*)?|-[a-zA-Z]*f[a-zA-Z]*)([[:space:]]|$)' <<<"$push_args" \
     || grep -Eq '[[:space:]]\+[^[:space:]]+' <<<"$push_args"; then
    block "force push is not allowed."
  fi
  if grep -Eq '[[:space:]](main|[^[:space:]]*:main|refs/heads/main)([[:space:]]|$)' <<<"$push_args"; then
    block "pushing to main is not allowed. Push a milestone/* branch and open a PR."
  fi
fi

exit 0
