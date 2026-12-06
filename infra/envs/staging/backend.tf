# Legacy account state bucket (01 §10); CI passes the bucket at init, its name is not committed.
# Planned and applied by CI only (CR-3 §2.2).
terraform {
  backend "s3" {
    key          = "envs/staging/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
