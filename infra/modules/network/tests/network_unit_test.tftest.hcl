# T-TF-01 (network): 01 §3 layout, single NAT by type and AZ, no 0.0.0.0/0 ingress, isolated tier with no
# route out, REJECT flow logs.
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
      arn = "arn:aws:logs:us-east-1:111122223333:log-group:sabeel-prod-vpc-flow-logs"
    }
  }

  mock_resource "aws_iam_role" {
    defaults = {
      arn = "arn:aws:iam::111122223333:role/sabeel-prod-vpc-flow-logs"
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
  name_prefix = "sabeel-prod-"
  vpc_cidr    = "10.40.0.0/20"
  nat_type    = "gateway"
  tags        = { Component = "network" }
}

run "prod_layout_matches_01_section_3" {
  command = plan

  assert {
    condition = (
      aws_subnet.public["a"].cidr_block == "10.40.0.0/26" && aws_subnet.public["b"].cidr_block == "10.40.0.64/26" &&
      aws_subnet.private["a"].cidr_block == "10.40.2.0/24" && aws_subnet.private["b"].cidr_block == "10.40.3.0/24" &&
      aws_subnet.isolated["a"].cidr_block == "10.40.4.0/26" && aws_subnet.isolated["b"].cidr_block == "10.40.4.64/26"
    )
    error_message = "Subnet CIDRs must follow 01 §3."
  }

  assert {
    condition     = aws_subnet.private["a"].availability_zone == "us-east-1a" && aws_subnet.private["b"].availability_zone == "us-east-1b"
    error_message = "Two AZs, a and b."
  }

  assert {
    condition     = alltrue([for s in aws_subnet.public : s.map_public_ip_on_launch == false])
    error_message = "No automatic public IPs."
  }

  assert {
    condition     = aws_vpc.main.enable_dns_hostnames && aws_vpc.main.enable_dns_support
    error_message = "DNS hostnames on (01 §3)."
  }

  assert {
    condition     = aws_vpc.main.tags["Component"] == "network"
    error_message = "Required tags must reach every resource."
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
    condition     = aws_route.private_via_nat_gateway[0].destination_cidr_block == "0.0.0.0/0" && aws_route.private_via_nat_gateway[0].nat_gateway_id == aws_nat_gateway.main[0].id && length(aws_route.private_via_nat_instance) == 0
    error_message = "Private subnets route 0.0.0.0/0 to the NAT."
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

run "staging_nat_instance" {
  command = plan

  variables {
    name_prefix = "sabeel-staging-"
    vpc_cidr    = "10.41.0.0/20"
    nat_type    = "instance"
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
    condition     = aws_instance.nat[0].user_data_replace_on_change && strcontains(aws_instance.nat[0].user_data, "swapon")
    error_message = "NAT setup must add swap before dnf (OOM on t4g.nano) and rerun when it changes."
  }

  assert {
    condition     = toset([for r in aws_vpc_security_group_ingress_rule.nat_https : r.cidr_ipv4]) == toset(["10.41.2.0/24", "10.41.3.0/24"])
    error_message = "The NAT accepts traffic only from the private subnets."
  }

  assert {
    condition     = aws_eip_association.nat[0].allocation_id == aws_eip.nat.id
    error_message = "The Elastic IP is associated with the NAT instance."
  }

  assert {
    condition     = length(aws_route.private_via_nat_instance) == 1 && length(aws_route.private_via_nat_gateway) == 0
    error_message = "Private subnets route 0.0.0.0/0 to the NAT instance."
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

run "isolated_tier_has_no_route_out" {
  command = plan

  assert {
    condition     = length(aws_route_table.isolated.route) == 0
    error_message = "The isolated route table has the local route only (01 §3)."
  }

  assert {
    condition = alltrue(concat(
      [for r in aws_network_acl.isolated.ingress : r.cidr_block == var.vpc_cidr],
      [for r in aws_network_acl.isolated.egress : r.cidr_block == var.vpc_cidr],
    ))
    error_message = "The isolated NACL allows only the VPC CIDR."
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

run "boundary_applied_to_roles" {
  command = plan

  variables {
    permissions_boundary_arn = "arn:aws:iam::111122223333:policy/sabeel-boundary-prod"
  }

  assert {
    condition     = aws_iam_role.flow_logs.permissions_boundary == "arn:aws:iam::111122223333:policy/sabeel-boundary-prod"
    error_message = "Roles carry the environment boundary (01 §8.1)."
  }
}

run "rejects_non_20_cidr" {
  command = plan

  variables {
    vpc_cidr = "10.40.0.0/16"
  }

  expect_failures = [var.vpc_cidr]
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
