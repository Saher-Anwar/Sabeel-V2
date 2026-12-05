# State of a dev stack: the dev account's state bucket, key envs/dev/<name>/terraform.tfstate (CR-3 §2.1).
#   terraform init -backend-config=backend.hcl -backend-config="key=envs/dev/<name>/terraform.tfstate"
terraform {
  backend "s3" {
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
