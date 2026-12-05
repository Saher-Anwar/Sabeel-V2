locals {
  account_id = data.aws_caller_identity.current.account_id
  region     = "us-east-1"

  state_bucket_name = "sabeel-tfstate-${local.account_id}"
  state_bucket_arn  = "arn:aws:s3:::${local.state_bucket_name}"

  oidc_host = "token.actions.githubusercontent.com"

  # Environments deployed from this account (CR-3 §2.3; staging and prod share the legacy account, 08 P2-25).
  deploy_envs = var.environment == "dev" ? ["dev"] : ["staging", "prod"]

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

  # Services whose ARNs carry the resource name: the boundary allows them on
  # "arn:aws:<service>:*:<account>:*sabeel-<env>-*" (role/, log-group:, trail/, budget/, alias/, topic names).
  # IAM CreatePolicy rejects a wildcard service ("arn:aws:*:..."), although SimulateCustomPolicy and
  # ValidatePolicy accept it, so every service needs its own ARN; scripts/tf_boundary_check.py rejects a
  # wildcard service. Only the services M1 deploys are listed: the boundary must stay under the
  # 6,144-character limit of a managed policy, and the milestones that add Lambda, SQS, RDS, Scheduler, SES
  # and CloudWatch alarms extend this list (backlog §Gaps G-17). KMS is named for its aliases only.
  named_services = ["budgets", "cloudtrail", "iam", "kms", "logs", "sns"]

  # S3 ARNs have no account and secrets use paths, so both get their own resource ARNs in the boundary.
  named_actions = concat(
    [for s in local.named_services : "${s}:*" if s != "kms"],
    ["kms:CreateAlias", "kms:DeleteAlias", "kms:UpdateAlias", "s3:*", "secretsmanager:*"],
  )

  # Services whose ARNs hold only an ID are allowed by the Environment tag instead (01 §8.1). M1 needs EC2
  # and KMS; the milestones that add API Gateway, Cognito, ACM and SES extend this list, CreateTagged and
  # DenyTagAdoption.
  tag_services = ["ec2", "kms"]

  # EC2 create calls. aws:RequestTag applies to every resource of a call, so an allow on a resource type
  # that a call only references (the VPC of a new subnet, the subnet of a new instance) would let a deploy
  # role build inside a legacy VPC. Types that some create call references therefore get their own
  # statement limited to the call that makes them; the existing resources a call references must pass
  # OwnTaggedResources (Environment = <env>).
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
