# EKS Cluster Module — Input Variables
#
# All variables have sensible Well-Architected defaults.
# The platform overrides these based on resource spec and environment.

# --- Cluster Configuration ---

variable "cluster_name" {
  description = "Name of the EKS cluster"
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes version for the EKS cluster"
  type        = string
  default     = "1.29"
}

variable "vpc_id" {
  description = "VPC ID where the cluster will be deployed"
  type        = string
}

variable "endpoint_public_access" {
  description = "Whether the Kubernetes API endpoint is publicly accessible"
  type        = bool
  default     = false # Private by default — Well-Architected Security
}

variable "cluster_log_types" {
  description = "EKS cluster log types to enable"
  type        = list(string)
  default     = ["api", "audit", "authenticator", "controllerManager", "scheduler"]
}

# --- Node Group Configuration ---

variable "node_instance_types" {
  description = "Instance types for the default node group (Graviton preferred)"
  type        = list(string)
  default     = ["m6g.large"] # Graviton — Well-Architected Sustainability
}

variable "node_desired_count" {
  description = "Desired number of nodes"
  type        = number
  default     = 3
}

variable "node_min_count" {
  description = "Minimum number of nodes (autoscaler lower bound)"
  type        = number
  default     = 2
}

variable "node_max_count" {
  description = "Maximum number of nodes (autoscaler upper bound)"
  type        = number
  default     = 10
}

variable "node_disk_size_gb" {
  description = "Disk size in GB for each node"
  type        = number
  default     = 50
}

variable "capacity_type" {
  description = "Capacity type: ON_DEMAND or SPOT"
  type        = string
  default     = "ON_DEMAND"

  validation {
    condition     = contains(["ON_DEMAND", "SPOT"], var.capacity_type)
    error_message = "Capacity type must be ON_DEMAND or SPOT."
  }
}

variable "node_labels" {
  description = "Kubernetes labels to apply to nodes"
  type        = map(string)
  default     = {}
}

# --- Metadata ---

variable "team" {
  description = "Team that owns this cluster"
  type        = string
}

variable "environment" {
  description = "Deployment environment (production, staging, development)"
  type        = string

  validation {
    condition     = contains(["production", "staging", "development"], var.environment)
    error_message = "Environment must be production, staging, or development."
  }
}

variable "region" {
  description = "AWS region for the cluster"
  type        = string
  default     = "us-east-1"
}

variable "tags" {
  description = "Tags to apply to all resources (cost allocation + governance)"
  type        = map(string)
  default     = {}
}
