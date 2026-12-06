# The account's VPC and this environment's subnets, built by the bootstrap (CR-5).
data "aws_vpc" "account" {
  tags = { Name = "sabeel-account-vpc" }
}

data "aws_subnets" "private" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.account.id]
  }

  tags = { Environment = var.environment, Tier = "private" }
}

data "aws_subnets" "isolated" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.account.id]
  }

  tags = { Environment = var.environment, Tier = "isolated" }
}
