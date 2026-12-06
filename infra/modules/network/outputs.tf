output "environments" {
  description = "Per environment: its /20, private and isolated subnet IDs (AZ order a, b) and private route table."
  value = {
    for e, block in local.env_blocks : e => {
      cidr                   = block
      private_subnet_ids     = [for k in ["a", "b"] : aws_subnet.private["${e}-${k}"].id]
      isolated_subnet_ids    = [for k in ["a", "b"] : aws_subnet.isolated["${e}-${k}"].id]
      private_route_table_id = aws_route_table.private[e].id
    }
  }
}

output "nat_public_ip" {
  description = "The NAT's Elastic IP: the account's stable egress address (Stripe key access policies, 00 OQ-6)."
  value       = aws_eip.nat.public_ip
}

output "public_subnet_ids" {
  description = "Public subnet IDs, in AZ order a, b."
  value       = [for k in ["a", "b"] : aws_subnet.public[k].id]
}

output "s3_endpoint_id" {
  description = "ID of the S3 gateway endpoint."
  value       = aws_vpc_endpoint.s3.id
}

output "vpc_cidr" {
  description = "CIDR of the VPC."
  value       = aws_vpc.main.cidr_block
}

output "vpc_id" {
  description = "ID of the VPC."
  value       = aws_vpc.main.id
}
