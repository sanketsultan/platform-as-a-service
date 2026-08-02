variable "bucket_name" {
  description = "Globally unique S3 bucket name"
  type        = string
}

variable "versioning_enabled" {
  description = "Enable versioning"
  type        = bool
  default     = true
}

variable "lifecycle_enabled" {
  description = "Enable lifecycle policies"
  type        = bool
  default     = true
}

variable "transition_to_ia_days" {
  description = "Days before transitioning to Infrequent Access"
  type        = number
  default     = 90
}

variable "transition_to_glacier_days" {
  description = "Days before transitioning to Glacier"
  type        = number
  default     = 365
}

variable "access_logging_enabled" {
  description = "Enable access logging"
  type        = bool
  default     = true
}

variable "logging_bucket" {
  description = "Target bucket for access logs (empty = self)"
  type        = string
  default     = ""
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
