# Terraform State Backend Configuration
#
# In production, state is stored in S3 with DynamoDB locking.
# This prevents state corruption when multiple operations run concurrently.
#
# Prerequisites:
#   1. S3 bucket: platform-terraform-state-<account-id>
#   2. DynamoDB table: platform-terraform-locks (partition key: LockID)
#   3. KMS key for state encryption

terraform {
  backend "s3" {
    bucket         = "platform-terraform-state"
    key            = "platform/terraform.tfstate"
    region         = "us-east-1"
    encrypt        = true
    dynamodb_table = "platform-terraform-locks"
    # kms_key_id   = "arn:aws:kms:us-east-1:ACCOUNT:key/KEY-ID"
  }
}

# Bootstrap resources for the state backend itself
# Run this once manually: terraform init && terraform apply

resource "aws_s3_bucket" "terraform_state" {
  bucket = "platform-terraform-state-${data.aws_caller_identity.current.account_id}"

  lifecycle {
    prevent_destroy = true
  }

  tags = {
    Name      = "Platform Terraform State"
    ManagedBy = "platform-bootstrap"
  }
}

resource "aws_s3_bucket_versioning" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id
  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "terraform_state" {
  bucket = aws_s3_bucket.terraform_state.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "aws:kms"
    }
  }
}

resource "aws_s3_bucket_public_access_block" "terraform_state" {
  bucket                  = aws_s3_bucket.terraform_state.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_dynamodb_table" "terraform_locks" {
  name         = "platform-terraform-locks"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "LockID"

  attribute {
    name = "LockID"
    type = "S"
  }

  tags = {
    Name      = "Platform Terraform Lock Table"
    ManagedBy = "platform-bootstrap"
  }
}

data "aws_caller_identity" "current" {}
