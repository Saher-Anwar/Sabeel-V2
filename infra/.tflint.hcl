# tflint (01 §10, 07 T-TF-04): the aws ruleset plus naming and documentation rules.
# Run from the repository root: `tflint --init --config infra/.tflint.hcl`, then
# `tflint --config "$PWD/infra/.tflint.hcl" --recursive` (see `make tf`).

config {
  # Modules are local only (01 §10): no registry modules, so nothing is downloaded to lint them.
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

plugin "aws" {
  enabled = true
  version = "0.50.0"
  source  = "github.com/terraform-linters/tflint-ruleset-aws"
}

rule "terraform_documented_variables" {
  enabled = true
}

rule "terraform_documented_outputs" {
  enabled = true
}

rule "terraform_naming_convention" {
  enabled = true
}

rule "terraform_unused_declarations" {
  enabled = true
}

rule "terraform_required_version" {
  enabled = true
}

rule "terraform_required_providers" {
  enabled = true
}
