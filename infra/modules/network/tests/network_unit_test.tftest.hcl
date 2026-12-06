# T-TF-01 (network): one VPC per account (CR-5) with the 01 §3 tiers per environment, single NAT by type
# and AZ, no 0.0.0.0/0 ingress, isolated tiers with no route out and only their own /20, REJECT flow logs.
mock_provider "aws" {

  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "111122223333"
    }
  }

  mock_data "aws_region" {
    defaults = {
      region = "us-east-1"
    }
  }

  mock_data "aws_iam_policy_document" {
    defaults = {
      json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}"
    }
  }

  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }

  mock_resource "aws_cloudwatch_log_group" {
    defaults = {
      arn = "arn:aws:logs:us-east-1:111122223333:log-group:sabeel-account-vpc-flow-logs"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::111122223333:role/sabeel-account-vpc-flow-logs"
    }
  }
}

# IDs that assertions compare are pinned, so they are known at plan time.
override_resource {
  target          = aws_subnet.public["a"]
  override_during = plan
  values          = { id = "subnet-public-a" }
}

override_resource {
  target          = aws_subnet.public["b"]
  override_during = plan
  values          = { id = "subnet-public-b" }
}

override_resource {
  target          = aws_nat_gateway.main[0]
  override_during = plan
  values          = { id = "nat-0123456789abcdef0" }
}

override_resource {
  target          = aws_eip.nat
  override_during = plan
  values          = { id = "eipalloc-0123456789abcdef0" }
}

variables {
  name_prefix  = "sabeel-account-"
  vpc_cidr     = "10.40.0.0/16"
  environments = ["dev", "staging", "prod"]
  nat_type     = "gateway"
  tags         = { Component = "network", Environment = "shared" }
}

run "one_vpc_with_a_fixed_block_per_environment" {
  command = plan

  assert {
    condition     = aws_subnet.public["a"].cidr_block == "10.40.0.0/26" && aws_subnet.public["b"].cidr_block == "10.40.0.64/26"
    error_message = "The shared public tier is in 10.40.0.0/20 (CR-5)."
  }

  assert {
    condition = (
      aws_subnet.private["prod-a"].cidr_block == "10.40.18.0/24" && aws_subnet.private["prod-b"].cidr_block == "10.40.19.0/24" &&
      aws_subnet.isolated["prod-a"].cidr_block == "10.40.20.0/26" && aws_subnet.isolated["prod-b"].cidr_block == "10.40.20.64/26"
    )
    error_message = "Prod keeps the 01 §3 offsets inside 10.40.16.0/20 (CR-5)."
  }

  assert {
    condition     = aws_subnet.private["staging-a"].cidr_block == "10.40.34.0/24" && aws_subnet.private["dev-a"].cidr_block == "10.40.50.0/24"
    error_message = "Staging is in 10.40.32.0/20, dev in 10.40.48.0/20 (CR-5)."
  }

  assert {
    condition     = aws_subnet.private["prod-a"].availability_zone == "us-east-1a" && aws_subnet.private["prod-b"].availability_zone == "us-east-1b"
    error_message = "Two AZs, a and b."
  }

  assert {
    condition = alltrue(concat(
      [for k, s in aws_subnet.private : s.tags["Environment"] == split("-", k)[0]],
      [for k, s in aws_subnet.isolated : s.tags["Environment"] == split("-", k)[0]],
    ))
    error_message = "Private and isolated subnets carry their environment's tag: only its CI role may use them (01 §8.1)."
  }

  assert {
    condition     = aws_vpc.main.tags["Environment"] == "shared" && aws_route_table.private["prod"].tags["Environment"] == "shared"
    error_message = "The VPC and route tables belong to no environment, so no CI role can change them (CR-5)."
  }

  assert {
    condition     = alltrue([for s in aws_subnet.public : s.map_public_ip_on_launch == false])
    error_message = "No automatic public IPs."
  }

  assert {
    condition     = aws_vpc.main.enable_dns_hostnames && aws_vpc.main.enable_dns_support
    error_message = "DNS hostnames on (01 §3)."
  }
}

run "blocks_do_not_move_when_an_environment_leaves" {
  command = plan

  variables {
    environments = ["staging", "prod"]
  }

  assert {
    condition     = aws_subnet.private["prod-a"].cidr_block == "10.40.18.0/24" && aws_subnet.private["staging-a"].cidr_block == "10.40.34.0/24"
    error_message = "Removing dev (CR-4 §4) must not move the staging or prod subnets."
  }

  assert {
    condition     = length(aws_subnet.private) == 4 && length(aws_route_table.private) == 2
    error_message = "Only the listed environments get subnets."
  }
}

run "gateway_nat_in_az_a_by_default" {
  command = plan

  assert {
    condition     = length(aws_nat_gateway.main) == 1 && length(aws_instance.nat) == 0
    error_message = "nat_type = gateway creates a NAT gateway only."
  }

  assert {
    condition     = aws_nat_gateway.main[0].subnet_id == aws_subnet.public["a"].id
    error_message = "The NAT sits in public subnet a by default."
  }

  assert {
    condition = alltrue([
      for r in aws_route.private_via_nat : r.destination_cidr_block == "0.0.0.0/0" && r.nat_gateway_id == aws_nat_gateway.main[0].id
    ]) && length(aws_route.private_via_nat) == 3
    error_message = "Every environment's private tier routes 0.0.0.0/0 to the one NAT."
  }
}

run "nat_az_b_moves_only_the_nat" {
  command = plan

  variables {
    nat_az = "b"
  }

  assert {
    condition     = aws_nat_gateway.main[0].subnet_id == aws_subnet.public["b"].id
    error_message = "nat_az = b puts the NAT in public subnet b."
  }

  assert {
    condition     = aws_nat_gateway.main[0].allocation_id == aws_eip.nat.id
    error_message = "The same Elastic IP resource follows the NAT (08 P2-13)."
  }
}

run "dev_account_nat_instance" {
  command = plan

  variables {
    nat_type = "instance"
  }

  assert {
    condition     = length(aws_nat_gateway.main) == 0 && length(aws_instance.nat) == 1
    error_message = "nat_type = instance creates the NAT instance only."
  }

  assert {
    condition     = aws_instance.nat[0].instance_type == "t4g.nano" && aws_instance.nat[0].source_dest_check == false
    error_message = "t4g.nano with source/destination check off (01 A-8)."
  }

  assert {
    condition     = one(aws_instance.nat[0].metadata_options).http_tokens == "required"
    error_message = "IMDSv2 only."
  }

  assert {
    condition     = one(aws_instance.nat[0].root_block_device).encrypted
    error_message = "Encrypted root volume."
  }

  assert {
    condition     = aws_instance.nat[0].user_data_replace_on_change && strcontains(aws_instance.nat[0].user_data, "swapon") && strcontains(aws_instance.nat[0].user_data, "-s 10.40.0.0/16")
    error_message = "NAT setup adds swap before dnf (OOM on t4g.nano), masquerades the whole VPC and reruns when it changes."
  }

  assert {
    condition = toset([for r in aws_vpc_security_group_ingress_rule.nat_https : r.cidr_ipv4]) == toset([
      "10.40.18.0/24", "10.40.19.0/24", "10.40.34.0/24", "10.40.35.0/24", "10.40.50.0/24", "10.40.51.0/24",
    ])
    error_message = "The NAT accepts traffic only from the private subnets."
  }

  assert {
    condition     = aws_eip_association.nat[0].allocation_id == aws_eip.nat.id
    error_message = "The Elastic IP is associated with the NAT instance."
  }

  assert {
    condition     = alltrue([for r in aws_route.private_via_nat : r.nat_gateway_id == null])
    error_message = "Private tiers route to the NAT instance, not a gateway."
  }
}

run "no_ingress_from_anywhere" {
  command = plan

  variables {
    nat_type = "instance"
  }

  assert {
    condition     = alltrue([for r in aws_vpc_security_group_ingress_rule.nat_https : r.cidr_ipv4 != "0.0.0.0/0"])
    error_message = "No security group ingress from 0.0.0.0/0 (T-TF-01)."
  }

  assert {
    condition     = length(aws_default_security_group.main.ingress) == 0 && length(aws_default_security_group.main.egress) == 0
    error_message = "The default security group has no rules."
  }
}

run "isolated_tiers_are_closed" {
  command = plan

  assert {
    condition     = alltrue([for rt in aws_route_table.isolated : length(rt.route) == 0])
    error_message = "Isolated route tables have the local route only (01 §3)."
  }

  assert {
    condition = alltrue(flatten([
      for e, acl in aws_network_acl.isolated : [
        for r in setunion(acl.ingress, acl.egress) : r.cidr_block == { prod = "10.40.16.0/20", staging = "10.40.32.0/20", dev = "10.40.48.0/20" }[e]
      ]
    ]))
    error_message = "Each isolated NACL allows only its environment's /20: staging cannot reach the prod database (CR-5)."
  }

  assert {
    condition     = aws_vpc_endpoint.s3.vpc_endpoint_type == "Gateway" && aws_vpc_endpoint.s3.service_name == "com.amazonaws.us-east-1.s3"
    error_message = "Free S3 gateway endpoint in us-east-1."
  }
}

run "reject_flow_logs" {
  command = plan

  assert {
    condition     = aws_flow_log.main.traffic_type == "REJECT"
    error_message = "Flow logs record REJECT only (01 A-17)."
  }

  assert {
    condition     = aws_cloudwatch_log_group.flow_logs.retention_in_days == 30
    error_message = "30-day retention by default (01 A-17)."
  }
}

run "rejects_non_16_cidr" {
  command = plan

  variables {
    vpc_cidr = "10.40.0.0/20"
  }

  expect_failures = [var.vpc_cidr]
}

run "rejects_environment_prefix" {
  command = plan

  variables {
    name_prefix = "sabeel-prod-"
  }

  expect_failures = [var.name_prefix]
}

run "rejects_unknown_environment" {
  command = plan

  variables {
    environments = ["qa"]
  }

  expect_failures = [var.environments]
}

run "rejects_bad_nat_type" {
  command = plan

  variables {
    nat_type = "none"
  }

  expect_failures = [var.nat_type]
}

run "rejects_bad_nat_az" {
  command = plan

  variables {
    nat_az = "c"
  }

  expect_failures = [var.nat_az]
}

run "rejects_other_region_az" {
  command = plan

  variables {
    availability_zones = ["us-west-2a", "us-west-2b"]
  }

  expect_failures = [var.availability_zones]
}

run "rejects_long_retention" {
  command = plan

  variables {
    flow_log_retention_days = 90
  }

  expect_failures = [var.flow_log_retention_days]
}
