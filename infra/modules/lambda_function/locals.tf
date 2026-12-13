locals {
  function_name = "${var.name_prefix}${var.name}"
  function_arn  = "arn:aws:lambda:${data.aws_region.current.region}:${data.aws_caller_identity.current.account_id}:function:${local.function_name}"

  # The ENI actions Lambda needs to place a function in the VPC; AWS requires Resource "*" for them.
  eni_actions = [
    "ec2:CreateNetworkInterface",
    "ec2:DescribeNetworkInterfaces",
    "ec2:DescribeSubnets",
    "ec2:DeleteNetworkInterface",
    "ec2:AssignPrivateIpAddresses",
    "ec2:UnassignPrivateIpAddresses",
  ]

  alias = var.alias_managed_by == "terraform" ? aws_lambda_alias.terraform[0] : aws_lambda_alias.ci[0]
}
