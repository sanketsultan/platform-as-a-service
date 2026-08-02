variable "bucket_name" {
  description = "Name of the S3 bucket"
  type        = string
}

variable "versioning_enabled" {
  description = "Enable versioning"
  type        = bool
  default     = true
}

variable "lifecycle_rules_enabled" {
  description = "Enable lifecycle rules for cost optimization"
  type        = bool
  default     = true
}

variable "lifecycle_transition_days" {
  description = "Days before transitioning objects to Infrequent Access"
  type        = number
  default     = 90
}

variable "access_logging_enabled" {
  description = "Enable access logging"
  type        = bool
  default     = true
}

variable "team" {
  description = "Team that owns this bucket"
  type        = string
}

variable "environment" {
  description = "Deployment environment"
  type        = string
}

variable "tags" {
  description = "Tags for all resources"
  type        = map(string)
  default     = {}
}
