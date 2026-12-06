# State lives in the bucket this root creates, under bootstrap/; first apply is local, then migrates
# (infra/README.md "Bootstrap an account").
terraform {
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
  }
}
