locals {
  account_id = data.aws_caller_identity.current.account_id
  region     = "us-east-1"

  state_bucket_name = "sabeel-tfstate-${local.account_id}"
  state_bucket_arn  = "arn:aws:s3:::${local.state_bucket_name}"
  account_trail_arn = "arn:aws:cloudtrail:${local.region}:${local.account_id}:trail/sabeel-account-trail"

  oidc_host = "token.actions.githubusercontent.com"

  # Environments deployed from this account (CR-3 §2.3); staging and prod use the dev account for now (CR-4).
  deploy_envs = var.environment == "legacy" ? ["staging", "prod"] : concat(["dev"], var.hosts_staging_prod ? ["staging", "prod"] : [])

  # Per deployable environment: CI role, the GitHub environment in the OIDC subject, and the names it owns.
  # Dev also owns the throwaway sabeel-tftest- prefix of the nightly apply tests (CR-3 §2.5, T-TF-05).
  envs = {
    for e in local.deploy_envs : e => {
      role_name     = e == "dev" ? "sabeel-ci-dev" : "sabeel-ci-apply-${e}"
      boundary_name = "sabeel-boundary-${e}"
      guard_name    = "sabeel-ci-guard-${e}"
      github_env    = e == "prod" ? "production" : e # ADR-09: the approval gate is the `production` environment
      names         = e == "dev" ? ["sabeel-dev-*", "sabeel-tftest-*"] : ["sabeel-${e}-*"]
      secrets       = e == "dev" ? ["sabeel/dev/*", "sabeel/tftest/*"] : ["sabeel/${e}/*"]
      state_prefix  = "envs/${e}/"
    }
  }

  # Services allowed by name: ARN region ("" where IAM rejects any) and resource-type prefix. Only M1's
  # services fit the 6,144-character limit; later milestones extend it (backlog G-17).
  named_arns = {
    budgets    = { region = "", type = "budget/" }
    cloudtrail = { region = "*", type = "trail/" }
    iam        = { region = "", type = "role/" }
    kms        = { region = "*", type = "alias/" }
    logs       = { region = "*", type = "log-group:*" }
    sns        = { region = "*", type = "" }
  }
  named_services = keys(local.named_arns)

  # S3 ARNs have no account and secrets use paths, so both get their own resource ARNs in the boundary.
  named_actions = concat(
    [for s in local.named_services : "${s}:*" if s != "kms"],
    ["kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias", "s3:*", "secretsmanager:*"],
  )

  # Services whose ARNs hold only an ID: allowed by the Environment tag instead (01 §8.1).
  tag_services = ["ec2", "kms"]

  # aws:RequestTag covers every resource of a call, so each type a create call only references gets its
  # own statement; otherwise a deploy role could build inside a legacy VPC.
  ec2_create_groups = [
    {
      sid     = "CreateTaggedEc2"
      types   = ["instance", "internet-gateway", "launch-template", "natgateway", "network-acl", "security-group-rule", "volume", "vpc-endpoint", "vpc-flow-log"]
      actions = ["ec2:AuthorizeSecurityGroupEgress", "ec2:AuthorizeSecurityGroupIngress", "ec2:CreateFlowLogs", "ec2:CreateInternetGateway", "ec2:CreateLaunchTemplate", "ec2:CreateNatGateway", "ec2:CreateNetworkAcl", "ec2:CreateVpcEndpoint", "ec2:RunInstances"]
    },
    { sid = "CreateTaggedVpc", types = ["vpc"], actions = ["ec2:CreateVpc"] },
    { sid = "CreateTaggedSubnet", types = ["subnet"], actions = ["ec2:CreateSubnet"] },
    { sid = "CreateTaggedSg", types = ["security-group"], actions = ["ec2:CreateSecurityGroup"] },
    { sid = "CreateTaggedEip", types = ["elastic-ip"], actions = ["ec2:AllocateAddress"] },
    { sid = "CreateTaggedRtb", types = ["route-table"], actions = ["ec2:CreateRouteTable"] },
    { sid = "CreateTaggedEni", types = ["network-interface"], actions = ["ec2:CreateNetworkInterface", "ec2:RunInstances"] },
  ]

  # Metadata reads Terraform needs to refresh state. Object, log-event, secret-value and user-list reads
  # are not here, and the CI guard policy denies them as well.
  read_actions = [
    "acm:Describe*", "acm:List*",
    "apigateway:GET",
    "budgets:Describe*", "budgets:ListTagsForResource", "budgets:View*",
    "cloudtrail:Describe*", "cloudtrail:Get*", "cloudtrail:List*",
    "cloudwatch:Describe*", "cloudwatch:GetDashboard", "cloudwatch:List*",
    "cognito-idp:Describe*", "cognito-idp:GetUserPoolMfaConfig", "cognito-idp:ListTagsForResource", "cognito-idp:ListUserPool*",
    "ec2:Describe*", "ec2:GetEbs*", "ec2:GetManagedPrefixListEntries", "ec2:GetSecurityGroupsForVpc",
    "iam:Get*", "iam:List*",
    "kms:Describe*", "kms:Get*", "kms:List*",
    "lambda:Get*", "lambda:List*",
    "logs:Describe*", "logs:ListTags*",
    "rds:Describe*", "rds:List*",
    "s3:Get*Configuration", "s3:GetAccountPublicAccessBlock", "s3:GetBucket*", "s3:ListAllMyBuckets",
    "scheduler:Get*", "scheduler:List*",
    "secretsmanager:Describe*", "secretsmanager:GetResourcePolicy", "secretsmanager:List*",
    "ses:GetAccount", "ses:GetConfigurationSet*", "ses:GetEmailIdentity", "ses:ListConfigurationSets", "ses:ListEmailIdentities",
    "sns:Get*", "sns:List*",
    "sqs:GetQueue*", "sqs:List*",
    "sts:GetCallerIdentity",
    "tag:GetResources",
  ]

  # The boundary allows only the reads of the services it can deploy (size limit, see named_services);
  # ci-plan, a policy of its own, keeps the whole list.
  boundary_read_actions = [
    for a in local.read_actions : a
    if contains(concat(local.named_services, local.tag_services, ["s3", "secretsmanager", "sts", "tag"]), split(":", a)[0])
  ]

  # Global or region-less services excluded from the us-east-1 region lock (NFR-22).
  global_actions = ["budgets:*", "ce:*", "health:*", "iam:*", "organizations:Describe*", "sts:*", "support:*"]
}
