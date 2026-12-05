output "isolated_subnet_ids" {
  description = "Isolated subnet IDs (RDS), in AZ order a, b."
  value       = [for k in ["a", "b"] : aws_subnet.isolated[k].id]
}

output "nat_public_ip" {
  description = "The NAT's Elastic IP: the stable egress address (Stripe key access policies, 00 OQ-6)."
  value       = aws_eip.nat.public_ip
}

output "private_route_table_id" {
  description = "Route table of the private subnets (NAT and S3 gateway endpoint)."
  value       = aws_route_table.private.id
}

output "private_subnet_ids" {
  description = "Private subnet IDs (Lambda ENIs), in AZ order a, b."
  value       = [for k in ["a", "b"] : aws_subnet.private[k].id]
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
