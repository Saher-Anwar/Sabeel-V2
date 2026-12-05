# Terraform creates the secrets only. Values are written out-of-band with PutSecretValue and never
# appear in code, tfvars, state or CI (ADR-14, 01 §8.2). There is deliberately no
# aws_secretsmanager_secret_version in this module.
resource "aws_secretsmanager_secret" "main" {
  #checkov:skip=CKV_AWS_149:Secrets use the AWS-managed key by design (ADR-14); CloudTrail logs every read.
  #checkov:skip=CKV2_AWS_57:No rotation Lambda: Stripe and Cloudflare offer no rotation API (00 OQ-11); rotation is the ADR-14 runbook.
  for_each = var.secrets

  name                    = "${var.name_prefix}${each.key}"
  description             = each.value.description
  recovery_window_in_days = var.recovery_window_in_days
  tags                    = var.tags
}

data "aws_iam_policy_document" "main" {
  for_each = var.secrets

  # ADR-14: deny GetSecretValue to every principal except the readers and the break-glass role.
  # With no allowed principal (no readers yet), the deny is unconditional.
  statement {
    sid       = "DenyReadExceptReaders"
    effect    = "Deny"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = ["*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    dynamic "condition" {
      for_each = length(concat(each.value.readers, var.break_glass_role_arns)) > 0 ? [1] : []

      content {
        test     = "ArnNotEquals"
        variable = "aws:PrincipalArn"
        values   = sort(distinct(concat(each.value.readers, var.break_glass_role_arns)))
      }
    }
  }
}

resource "aws_secretsmanager_secret_policy" "main" {
  for_each = var.secrets

  secret_arn          = aws_secretsmanager_secret.main[each.key].arn
  policy              = data.aws_iam_policy_document.main[each.key].json
  block_public_policy = true
}
