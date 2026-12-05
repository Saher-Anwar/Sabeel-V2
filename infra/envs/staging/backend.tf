# State of staging: the legacy account's state bucket (01 §10). The bucket name holds the legacy account id,
# which is not committed (CLAUDE.md); CI passes it:
#   terraform init -backend-config="bucket=$TF_STATE_BUCKET"
# Planned and applied by CI only (CR-3 §2.2).
terraform {
  backend "s3" {
    key          = "envs/staging/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
