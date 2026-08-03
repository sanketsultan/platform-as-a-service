# IAM Role for the Platform Service
#
# The platform API assumes this role to provision infrastructure.
# Follows least-privilege: only the permissions needed to manage
# EKS, RDS, VPC, S3, and supporting resources.

data "aws_caller_identity" "platform" {}

resource "aws_iam_role" "platform_service" {
  name = "platform-service-role"
  path = "/platform/"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Principal = {
          Service = "ec2.amazonaws.com"
        }
        Action = "sts:AssumeRole"
      },
      {
        Effect = "Allow"
        Principal = {
          AWS = "arn:aws:iam::${data.aws_caller_identity.platform.account_id}:root"
        }
        Action = "sts:AssumeRole"
        Condition = {
          StringEquals = {
            "aws:PrincipalTag/Service" = "platform-as-a-service"
          }
        }
      }
    ]
  })

  tags = {
    Service   = "platform-as-a-service"
    ManagedBy = "platform-bootstrap"
  }
}

# EKS permissions
resource "aws_iam_role_policy" "platform_eks" {
  name = "platform-eks-management"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "eks:CreateCluster", "eks:DeleteCluster", "eks:DescribeCluster",
          "eks:UpdateClusterConfig", "eks:UpdateClusterVersion",
          "eks:CreateNodegroup", "eks:DeleteNodegroup", "eks:DescribeNodegroup",
          "eks:UpdateNodegroupConfig", "eks:ListClusters", "eks:ListNodegroups",
          "eks:CreateAddon", "eks:DeleteAddon", "eks:DescribeAddon",
          "eks:TagResource", "eks:UntagResource"
        ]
        Resource = "*"
        Condition = {
          StringEquals = { "aws:RequestTag/ManagedBy" = "platform-as-a-service" }
        }
      }
    ]
  })
}

# RDS permissions
resource "aws_iam_role_policy" "platform_rds" {
  name = "platform-rds-management"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "rds:CreateDBInstance", "rds:DeleteDBInstance", "rds:DescribeDBInstances",
          "rds:ModifyDBInstance", "rds:CreateDBSubnetGroup", "rds:DeleteDBSubnetGroup",
          "rds:CreateDBParameterGroup", "rds:DeleteDBParameterGroup",
          "rds:AddTagsToResource", "rds:RemoveTagsFromResource"
        ]
        Resource = "*"
        Condition = {
          StringEquals = { "aws:RequestTag/ManagedBy" = "platform-as-a-service" }
        }
      }
    ]
  })
}

# VPC / Networking permissions
resource "aws_iam_role_policy" "platform_networking" {
  name = "platform-networking"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "ec2:CreateVpc", "ec2:DeleteVpc", "ec2:DescribeVpcs",
          "ec2:CreateSubnet", "ec2:DeleteSubnet", "ec2:DescribeSubnets",
          "ec2:CreateInternetGateway", "ec2:DeleteInternetGateway",
          "ec2:CreateNatGateway", "ec2:DeleteNatGateway",
          "ec2:CreateRouteTable", "ec2:DeleteRouteTable", "ec2:CreateRoute",
          "ec2:CreateSecurityGroup", "ec2:DeleteSecurityGroup",
          "ec2:AuthorizeSecurityGroupIngress", "ec2:RevokeSecurityGroupIngress",
          "ec2:CreateFlowLogs", "ec2:DeleteFlowLogs",
          "ec2:AllocateAddress", "ec2:ReleaseAddress",
          "ec2:CreateTags", "ec2:DescribeAvailabilityZones"
        ]
        Resource = "*"
      }
    ]
  })
}

# S3 permissions
resource "aws_iam_role_policy" "platform_s3" {
  name = "platform-s3-management"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "s3:CreateBucket", "s3:DeleteBucket", "s3:PutBucketPolicy",
          "s3:PutBucketVersioning", "s3:PutEncryptionConfiguration",
          "s3:PutBucketPublicAccessBlock", "s3:PutBucketLogging",
          "s3:PutLifecycleConfiguration", "s3:PutBucketTagging"
        ]
        Resource = "arn:aws:s3:::platform-*"
      }
    ]
  })
}

# KMS permissions (for encryption keys)
resource "aws_iam_role_policy" "platform_kms" {
  name = "platform-kms"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "kms:CreateKey", "kms:DescribeKey", "kms:EnableKeyRotation",
          "kms:CreateAlias", "kms:DeleteAlias", "kms:TagResource",
          "kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey"
        ]
        Resource = "*"
      }
    ]
  })
}

# Secrets Manager
resource "aws_iam_role_policy" "platform_secrets" {
  name = "platform-secrets"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:CreateSecret", "secretsmanager:DeleteSecret",
                    "secretsmanager:PutSecretValue", "secretsmanager:TagResource"]
        Resource = "arn:aws:secretsmanager:*:*:secret:platform/*"
      }
    ]
  })
}

# IAM (for creating roles per resource)
resource "aws_iam_role_policy" "platform_iam" {
  name = "platform-iam"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "iam:CreateRole", "iam:DeleteRole", "iam:AttachRolePolicy",
          "iam:DetachRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy",
          "iam:CreateOpenIDConnectProvider", "iam:DeleteOpenIDConnectProvider",
          "iam:TagRole", "iam:PassRole", "iam:GetRole"
        ]
        Resource = [
          "arn:aws:iam::*:role/platform-*",
          "arn:aws:iam::*:oidc-provider/*"
        ]
      }
    ]
  })
}

# Terraform state access
resource "aws_iam_role_policy" "platform_state" {
  name = "platform-terraform-state"
  role = aws_iam_role.platform_service.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "arn:aws:s3:::platform-terraform-state*/*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket"]
        Resource = "arn:aws:s3:::platform-terraform-state*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem"]
        Resource = "arn:aws:dynamodb:*:*:table/platform-terraform-locks"
      }
    ]
  })
}

output "platform_role_arn" {
  value = aws_iam_role.platform_service.arn
}
