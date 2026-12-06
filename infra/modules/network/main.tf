data "aws_caller_identity" "current" {}

data "aws_region" "current" {}

# --- VPC: one per account, applied by the bootstrap (CR-5) ---------------------------------------

resource "aws_vpc" "main" {
  cidr_block           = var.vpc_cidr
  enable_dns_hostnames = true
  enable_dns_support   = true

  tags = merge(var.tags, { Name = "${var.name_prefix}vpc" })
}

# The default security group keeps no rules, so nothing can use it by accident.
resource "aws_default_security_group" "main" {
  vpc_id  = aws_vpc.main.id
  ingress = []
  egress  = []

  tags = merge(var.tags, { Name = "${var.name_prefix}default-unused" })
}

resource "aws_internet_gateway" "main" {
  vpc_id = aws_vpc.main.id

  tags = merge(var.tags, { Name = "${var.name_prefix}igw" })
}

# --- Subnets (01 §3): shared public tier; private and isolated per environment ------------------

resource "aws_subnet" "public" {
  for_each = local.public

  vpc_id                  = aws_vpc.main.id
  availability_zone       = each.value.az
  cidr_block              = each.value.cidr
  map_public_ip_on_launch = false # the NAT uses its own Elastic IP

  tags = merge(var.tags, { Name = "${var.name_prefix}public-${each.key}", Tier = "public" })
}

# Tagged with their environment: its CI role may place ENIs there, never in another's (01 §8.1).
resource "aws_subnet" "private" {
  for_each = local.tiers

  vpc_id            = aws_vpc.main.id
  availability_zone = each.value.az
  cidr_block        = each.value.private

  tags = merge(var.tags, { Name = "${var.name_prefix}${each.value.env}-private-${each.value.zone}", Tier = "private", Environment = each.value.env })
}

resource "aws_subnet" "isolated" {
  for_each = local.tiers

  vpc_id            = aws_vpc.main.id
  availability_zone = each.value.az
  cidr_block        = each.value.isolated

  tags = merge(var.tags, { Name = "${var.name_prefix}${each.value.env}-isolated-${each.value.zone}", Tier = "isolated", Environment = each.value.env })
}

# --- Route tables (01 §3: public -> IGW; private -> NAT + S3 endpoint; isolated -> local only) ---

resource "aws_route_table" "public" {
  vpc_id = aws_vpc.main.id

  tags = merge(var.tags, { Name = "${var.name_prefix}public" })
}

resource "aws_route" "public_internet" {
  route_table_id         = aws_route_table.public.id
  destination_cidr_block = "0.0.0.0/0"
  gateway_id             = aws_internet_gateway.main.id
}

resource "aws_route_table_association" "public" {
  for_each = aws_subnet.public

  subnet_id      = each.value.id
  route_table_id = aws_route_table.public.id
}

# One private route table per environment, both AZs to the single NAT (01 A-8).
resource "aws_route_table" "private" {
  for_each = local.env_blocks

  vpc_id = aws_vpc.main.id

  tags = merge(var.tags, { Name = "${var.name_prefix}${each.key}-private" })
}

resource "aws_route_table_association" "private" {
  for_each = local.tiers

  subnet_id      = aws_subnet.private[each.key].id
  route_table_id = aws_route_table.private[each.value.env].id
}

# route = [] makes Terraform remove any route added by hand: the isolated tier has `local` only.
resource "aws_route_table" "isolated" {
  for_each = local.env_blocks

  vpc_id = aws_vpc.main.id
  route  = []

  tags = merge(var.tags, { Name = "${var.name_prefix}${each.key}-isolated" })
}

resource "aws_route_table_association" "isolated" {
  for_each = local.tiers

  subnet_id      = aws_subnet.isolated[each.key].id
  route_table_id = aws_route_table.isolated[each.value.env].id
}

# --- NAT (01 A-8): one per account, in var.nat_az. The Elastic IP is its own resource, so a NAT-AZ
# switch keeps the address that Stripe key access policies allow (01 §9, 07 T-TF-03).
resource "aws_eip" "nat" {
  #checkov:skip=CKV2_AWS_19:The EIP is attached to the NAT gateway (allocation_id) or the NAT instance (aws_eip_association), which this check does not follow.
  domain = "vpc"

  tags = merge(var.tags, { Name = "${var.name_prefix}nat" })

  depends_on = [aws_internet_gateway.main]
}

resource "aws_nat_gateway" "main" {
  count = var.nat_type == "gateway" ? 1 : 0

  allocation_id = aws_eip.nat.id
  subnet_id     = aws_subnet.public[var.nat_az].id

  tags = merge(var.tags, { Name = "${var.name_prefix}nat-${var.nat_az}" })
}

# Latest Amazon Linux 2023 arm64 (standard, not minimal).
data "aws_ami" "nat" {
  count = var.nat_type == "instance" ? 1 : 0

  most_recent = true
  owners      = ["amazon"]

  filter {
    name   = "name"
    values = ["al2023-ami-2023.*-kernel-6.*-arm64"]
  }

  filter {
    name   = "architecture"
    values = ["arm64"]
  }
}

resource "aws_security_group" "nat" {
  count = var.nat_type == "instance" ? 1 : 0

  name        = "${var.name_prefix}nat"
  description = "NAT instance: HTTPS from the private subnets, HTTPS out (01 sec 3 sg-nat)"
  vpc_id      = aws_vpc.main.id

  tags = merge(var.tags, { Name = "${var.name_prefix}nat" })
}

# 01 §3 allows all traffic through sg-nat. The app security groups only send TCP 443 to the internet
# (01 §3), so the NAT forwards TCP 443 only: the same traffic, with no open egress rule.
resource "aws_vpc_security_group_ingress_rule" "nat_https" {
  for_each = var.nat_type == "instance" ? toset(local.private_cidrs) : toset([])

  security_group_id = aws_security_group.nat[0].id
  description       = "HTTPS from private subnet ${each.key}"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = each.key
}

resource "aws_vpc_security_group_egress_rule" "nat_https" {
  count = var.nat_type == "instance" ? 1 : 0

  security_group_id = aws_security_group.nat[0].id
  description       = "HTTPS to the internet (Stripe, AWS regional endpoints, OS packages)"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = "0.0.0.0/0"
}

resource "aws_instance" "nat" {
  #checkov:skip=CKV2_AWS_41:The NAT instance calls no AWS API, so it has no instance profile (least privilege).
  #checkov:skip=CKV_AWS_126:No detailed monitoring on the dev account's NAT instance: cost (08 §1); the legacy account uses a NAT gateway.
  count = var.nat_type == "instance" ? 1 : 0

  ami                    = data.aws_ami.nat[0].id
  instance_type          = var.nat_instance_type
  subnet_id              = aws_subnet.public[var.nat_az].id
  vpc_security_group_ids = [aws_security_group.nat[0].id]
  source_dest_check      = false
  ebs_optimized          = true
  monitoring             = false

  # The EIP is associated after boot, so package installs retry until the instance has egress.
  # A t4g.nano has too little memory for dnf: add swap first, or dnf is OOM-killed.
  user_data_replace_on_change = true
  user_data                   = <<-EOT
    #!/bin/bash
    set -euo pipefail
    if [ ! -f /swapfile ]; then
      dd if=/dev/zero of=/swapfile bs=1M count=1024 && chmod 600 /swapfile && mkswap /swapfile
      echo '/swapfile none swap defaults 0 0' >> /etc/fstab
    fi
    swapon -a
    until dnf install -y --setopt=install_weak_deps=False iptables-services; do sleep 10; done
    echo 'net.ipv4.ip_forward = 1' > /etc/sysctl.d/90-nat.conf
    sysctl --system
    systemctl enable --now iptables
    iface="$(ip route show default | awk '{print $5; exit}')"
    iptables -F FORWARD
    iptables -t nat -A POSTROUTING -o "$iface" -s ${var.vpc_cidr} -j MASQUERADE
    service iptables save
    echo "sabeel-nat: ready" > /dev/console
  EOT

  metadata_options {
    http_endpoint = "enabled"
    http_tokens   = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 8
    encrypted   = true
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}nat-${var.nat_az}" })

  lifecycle {
    # A new AMI must not replace the NAT on an unrelated apply; patching is a deliberate replace.
    ignore_changes = [ami]
  }
}

resource "aws_eip_association" "nat" {
  count = var.nat_type == "instance" ? 1 : 0

  allocation_id = aws_eip.nat.id
  instance_id   = aws_instance.nat[0].id
}

resource "aws_route" "private_via_nat" {
  for_each = aws_route_table.private

  route_table_id         = each.value.id
  destination_cidr_block = "0.0.0.0/0"
  nat_gateway_id         = var.nat_type == "gateway" ? aws_nat_gateway.main[0].id : null
  network_interface_id   = var.nat_type == "instance" ? aws_instance.nat[0].primary_network_interface_id : null
}

# --- S3 gateway endpoint (free; private route tables only, 01 §3) -------------------------------

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.main.id
  service_name      = "com.amazonaws.${data.aws_region.current.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [for rt in aws_route_table.private : rt.id]

  tags = merge(var.tags, { Name = "${var.name_prefix}s3" })
}

# --- NACLs (01 §3): default on public and private; each isolated tier allows only its env's /20 --

resource "aws_network_acl" "isolated" {
  for_each = local.env_blocks

  vpc_id     = aws_vpc.main.id
  subnet_ids = [for k, t in local.tiers : aws_subnet.isolated[k].id if t.env == each.key]

  ingress {
    rule_no    = 100
    action     = "allow"
    protocol   = "-1"
    from_port  = 0
    to_port    = 0
    cidr_block = each.value
  }

  egress {
    rule_no    = 100
    action     = "allow"
    protocol   = "-1"
    from_port  = 0
    to_port    = 0
    cidr_block = each.value
  }

  tags = merge(var.tags, { Name = "${var.name_prefix}${each.key}-isolated" })
}

# --- Flow logs, REJECT only (01 A-17) -----------------------------------------------------------

resource "aws_cloudwatch_log_group" "flow_logs" {
  #checkov:skip=CKV_AWS_158:Log groups use the service-owned key, not a CMK (01 A-10).
  #checkov:skip=CKV_AWS_338:Retention is at most 30 days by design to bound PII retention (01 A-17).
  name              = "${var.name_prefix}vpc-flow-logs"
  retention_in_days = var.flow_log_retention_days

  tags = var.tags
}

data "aws_iam_policy_document" "flow_logs_trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["vpc-flow-logs.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceAccount"
      values   = [data.aws_caller_identity.current.account_id]
    }

    condition {
      test     = "ArnLike"
      variable = "aws:SourceArn"
      values   = ["arn:aws:ec2:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:vpc-flow-log/*"]
    }
  }
}

resource "aws_iam_role" "flow_logs" {
  name               = "${var.name_prefix}vpc-flow-logs"
  assume_role_policy = data.aws_iam_policy_document.flow_logs_trust.json

  tags = var.tags
}

data "aws_iam_policy_document" "flow_logs" {
  statement {
    actions = [
      "logs:CreateLogStream",
      "logs:DescribeLogStreams",
      "logs:PutLogEvents",
    ]
    resources = ["${aws_cloudwatch_log_group.flow_logs.arn}:*"]
  }
}

resource "aws_iam_role_policy" "flow_logs" {
  name   = "write-flow-logs"
  role   = aws_iam_role.flow_logs.id
  policy = data.aws_iam_policy_document.flow_logs.json
}

resource "aws_flow_log" "main" {
  vpc_id               = aws_vpc.main.id
  traffic_type         = "REJECT"
  log_destination_type = "cloud-watch-logs"
  log_destination      = aws_cloudwatch_log_group.flow_logs.arn
  iam_role_arn         = aws_iam_role.flow_logs.arn

  tags = merge(var.tags, { Name = "${var.name_prefix}vpc-reject" })
}
