# infra

Terraform only; the layout is fixed by [01 §10](../docs/proposed/01-architecture.md) and the design of the
environments by [CR-3](../docs/proposed/cr-3-environments.md).

```
global/{bootstrap,org}/      account bootstrap, once per account (M1.1)
envs/{dev,staging,prod}/     root modules (M1.6); dev is one stack per developer, in the dev account
modules/<module>/            small local modules, each with tests/*.tftest.hcl (M1.2 – M1.5)
```

**Empty until M1.** M0 only creates the directories, `.tflint.hcl` and `.checkov.yaml`, so the CI infra stage
(`terraform fmt`, `validate`, `tflint`, `checkov`) has its configuration and runs green on an empty tree.

Rules that apply from the first module (CLAUDE.md, CR-3 §2.2): `plan`, `apply` and `destroy` run locally only for
`envs/dev`; staging and prod are changed by CI only.
