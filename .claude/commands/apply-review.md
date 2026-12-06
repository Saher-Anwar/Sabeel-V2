---
description: Apply my decisions from a milestone review
argument-hint: <milestone-id>
---

On branch milestone/$1-*, apply the decisions in docs/build/reviews/$1.md.
- Accept: apply the fix. Modify: apply my version. Reject: change nothing; note the reason in docs/build/progress.md.
- If any finding has an empty Decision column, stop and ask me about it before changing anything.
Add or update tests for every fix. Run the full suite, lint and type check until green.
If a fix changes Terraform, plan for envs/dev and wait for my approval before applying.
If a fix requires a design change, stop and tell me (that goes through a design change request).
Summarise what changed per finding ID. Don't merge.