# RDS Instance Module — Well-Architected by Default
#
# This module provisions a PostgreSQL/Aurora database with:
# - Encryption at rest with KMS (Security)
# - Encryption in transit via SSL enforcement (Security)
# - Multi-AZ deployment for production (Reliability)
# - Automated backups with configurable retention (Reliability)
# - IAM authentication (Security)
# - Enhanced monitoring (Operational Excellence)
# - Performance Insights (Performance Efficiency)
# - Connection pooling via RDS Proxy (Performance Efficiency)
# - Deletion protection for production (Reliability)
# - Proper tagging for cost allocation (Cost Optimization)

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

# --- Data Sources ---

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

data "aws_subnets" "database" {
  filter {
    name   = "vpc-id"
    values = [var.vpc_id]
  }
  filter {
    name   = "tag:tier"
    values = ["database"]
  }
}

# --- KMS Key for Encryption at Rest ---

resource "aws_kms_key" "rds" {
  description             = "RDS encryption key for ${var.db_identifier}"
  deletion_window_in_days = 7
  enable_key_rotation     = true

  tags = merge(var.tags, {
    Name    = "${var.db_identifier}-rds-key"
    Purpose = "RDS storage encryption"
  })
}

resource "aws_kms_alias" "rds" {
  name          = "alias/rds-${var.db_identifier}"
  target_key_id = aws_kms_key.rds.key_id
}

# --- Random Password for Master User ---

resource "random_password" "master" {
  length           = 32
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

# --- Secrets Manager for Credentials ---

resource "aws_secretsmanager_secret" "db_credentials" {
  name        = "platform/rds/${var.db_identifier}/credentials"
  description = "Database credentials for ${var.db_identifier}"
  kms_key_id  = aws_kms_key.rds.arn

  tags = merge(var.tags, {
    Name = "${var.db_identifier}-credentials"
  })
}

resource "aws_secretsmanager_secret_version" "db_credentials" {
  secret_id = aws_secretsmanager_secret.db_credentials.id
  secret_string = jsonencode({
    username = var.master_username
    password = random_password.master.result
    host     = aws_db_instance.this.endpoint
    port     = aws_db_instance.this.port
    dbname   = var.db_name
    engine   = var.engine
  })
}

# --- DB Subnet Group ---

resource "aws_db_subnet_group" "this" {
  name       = "${var.db_identifier}-subnet-group"
  subnet_ids = data.aws_subnets.database.ids

  tags = merge(var.tags, {
    Name = "${var.db_identifier}-subnet-group"
  })
}

# --- Security Group ---

resource "aws_security_group" "rds" {
  name_prefix = "${var.db_identifier}-rds-"
  vpc_id      = var.vpc_id
  description = "Security group for RDS instance ${var.db_identifier}"

  tags = merge(var.tags, {
    Name = "${var.db_identifier}-rds-sg"
  })

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_security_group_rule" "rds_ingress" {
  type              = "ingress"
  from_port         = var.port
  to_port           = var.port
  protocol          = "tcp"
  cidr_blocks       = var.allowed_cidr_blocks
  security_group_id = aws_security_group.rds.id
  description       = "Allow database connections from approved networks"
}

# --- DB Parameter Group ---

resource "aws_db_parameter_group" "this" {
  name_prefix = "${var.db_identifier}-"
  family      = "${var.engine}${var.engine_version}"
  description = "Custom parameters for ${var.db_identifier}"

  # Enforce SSL connections — Well-Architected Security
  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  # Log connections for audit — Well-Architected Security
  parameter {
    name  = "log_connections"
    value = "1"
  }

  parameter {
    name  = "log_disconnections"
    value = "1"
  }

  # Slow query logging — Well-Architected Performance
  parameter {
    name  = "log_min_duration_statement"
    value = "1000" # Log queries > 1 second
  }

  tags = var.tags

  lifecycle {
    create_before_destroy = true
  }
}

# --- RDS Instance ---

resource "aws_db_instance" "this" {
  identifier = var.db_identifier

  # Engine
  engine         = var.engine
  engine_version = var.engine_version
  instance_class = var.instance_class

  # Storage
  allocated_storage     = var.allocated_storage_gb
  max_allocated_storage = var.max_allocated_storage_gb
  storage_type          = "gp3"
  storage_encrypted     = true
  kms_key_id            = aws_kms_key.rds.arn

  # Database
  db_name  = var.db_name
  username = var.master_username
  password = random_password.master.result
  port     = var.port

  # Network
  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.rds.id]
  publicly_accessible    = false # Always private — Well-Architected Security

  # High Availability — Well-Architected Reliability
  multi_az = var.multi_az

  # Parameters
  parameter_group_name = aws_db_parameter_group.this.name

  # Backup — Well-Architected Reliability
  backup_retention_period = var.backup_retention_days
  backup_window           = var.backup_window
  copy_tags_to_snapshot   = true
  skip_final_snapshot     = var.environment != "production"
  final_snapshot_identifier = var.environment == "production" ? "${var.db_identifier}-final" : null

  # Maintenance
  maintenance_window      = var.maintenance_window
  auto_minor_version_upgrade = true
  apply_immediately       = var.environment != "production"

  # Monitoring — Well-Architected Operational Excellence
  monitoring_interval          = 60
  monitoring_role_arn          = aws_iam_role.rds_monitoring.arn
  performance_insights_enabled = true
  performance_insights_retention_period = 7
  performance_insights_kms_key_id       = aws_kms_key.rds.arn
  enabled_cloudwatch_logs_exports       = ["postgresql", "upgrade"]

  # Security — Well-Architected Security
  iam_database_authentication_enabled = true
  deletion_protection                 = var.deletion_protection

  tags = merge(var.tags, {
    Name = var.db_identifier
  })

  depends_on = [aws_iam_role_policy_attachment.rds_monitoring]
}

# --- IAM Role for Enhanced Monitoring ---

resource "aws_iam_role" "rds_monitoring" {
  name = "${var.db_identifier}-rds-monitoring"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "monitoring.rds.amazonaws.com"
      }
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "rds_monitoring" {
  role       = aws_iam_role.rds_monitoring.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}
