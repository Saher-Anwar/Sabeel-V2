# Bootstrap state lives in the bucket it creates, under bootstrap/ (01 §10 "State"). The first apply in an
# account runs with local state, then migrates; see infra/README.md "Bootstrap an account".
# The bucket is passed at init: -backend-config="bucket=sabeel-tfstate-<account id>".
terraform {
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
