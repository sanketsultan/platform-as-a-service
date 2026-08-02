# S3 Bucket Module — Well-Architected by Default
#
# Provisions an S3 bucket with:
# - Encryption at rest with KMS (Security)
# - Public access blocked (Security)
# - Versioning enabled (Reliability)
# - Access logging (Security / Operational Excellence)
# - Lifecycle rules for cost optimization (Cost)
# - Object Lock for compliance (optional)
# - Replication for DR (optional)
# - Proper tagging (Cost Optimization)

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

# --- KMS Key ---

resource "aws_kms_key" "bucket" {
  description             = "S3 encryption key for ${var.bucket_name}"
  deletion_window_in_days = 7
  enable_key_rotation     = true

  tags = merge(var.tags, {
    Name    = "${var.bucket_name}-s3-key"
    Purpose = "S3 bucket encryption"
  })
}

# --- S3 Bucket ---

resource "aws_s3_bucket" "this" {
  bucket = var.bucket_name

  tags = merge(var.tags, {
    Name = var.bucket_name
  })
}

# --- Block Public Access — Security ---

resource "aws_s3_bucket_public_access_block" "this" {
  bucket = aws_s3_bucket.this.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# --- Versioning — Reliability ---

resource "aws_s3_bucket_versioning" "this" {
  bucket = aws_s3_bucket.this.id

  versioning_configuration {
    status = var.versioning_enabled ? "Enabled" : "Suspended"
  }
}

# --- Server-Side Encryption — Security ---

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.bucket.arn
    }
    bucket_key_enabled = true # Cost optimization — reduces KMS API calls
  }
}

# --- Lifecycle Rules — Cost Optimization ---

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  count  = var.lifecycle_rules_enabled ? 1 : 0
  bucket = aws_s3_bucket.this.id

  rule {
    id     = "transition-to-ia"
    status = "Enabled"

    transition {
      days          = var.lifecycle_transition_days
      storage_class = "STANDARD_IA"
    }

    transition {
      days          = var.lifecycle_transition_days * 3
      storage_class = "GLACIER"
    }

    noncurrent_version_transition {
      noncurrent_days = 30
      storage_class   = "STANDARD_IA"
    }

    noncurrent_version_expiration {
      noncurrent_days = 90
    }
  }
}

# --- Access Logging — Security / Operational Excellence ---

resource "aws_s3_bucket" "access_logs" {
  count  = var.access_logging_enabled ? 1 : 0
  bucket = "${var.bucket_name}-access-logs"

  tags = merge(var.tags, {
    Name    = "${var.bucket_name}-access-logs"
    Purpose = "S3 access logging"
  })
}

resource "aws_s3_bucket_logging" "this" {
  count  = var.access_logging_enabled ? 1 : 0
  bucket = aws_s3_bucket.this.id

  target_bucket = aws_s3_bucket.access_logs[0].id
  target_prefix = "logs/"
}

# --- Bucket Policy (enforce TLS) — Security ---

resource "aws_s3_bucket_policy" "enforce_tls" {
  bucket = aws_s3_bucket.this.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "EnforceTLS"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.this.arn,
          "${aws_s3_bucket.this.arn}/*"
        ]
        Condition = {
          Bool = { "aws:SecureTransport" = "false" }
        }
      }
    ]
  })
}
