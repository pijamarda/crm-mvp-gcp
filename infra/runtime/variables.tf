variable "project_id" {
  type        = string
  description = "Google Cloud Project ID."
}

variable "region" {
  type        = string
  description = "GCP region matching infra/base."
  default     = "europe-southwest1"
}

variable "state_bucket_name" {
  type        = string
  description = "GCS bucket holding OpenTofu remote state for infra/base."
}

variable "base_state_prefix" {
  type        = string
  description = "GCS prefix for infra/base remote state."
  default     = "school-crm/base"
}

variable "image_tag" {
  type        = string
  description = "Container image tag or digest in Artifact Registry."
  default     = "latest"
}

variable "db_tier" {
  type        = string
  description = "Cloud SQL PostgreSQL tier (db-f1-micro keeps demo costs minimal)."
  default     = "db-f1-micro"
}

variable "db_activation_policy" {
  type        = string
  description = "Cloud SQL activation policy: ALWAYS (running) or NEVER (paused, ~1.70 EUR/mo disk-only)."
  default     = "ALWAYS"

  validation {
    condition     = contains(["ALWAYS", "NEVER"], var.db_activation_policy)
    error_message = "db_activation_policy must be ALWAYS or NEVER."
  }
}

variable "db_deletion_protection" {
  type        = bool
  description = "Keep false for ephemeral demo environments so demo-down can destroy Cloud SQL cleanly."
  default     = false
}

variable "max_instance_count" {
  type        = number
  description = "Upper bound on Cloud Run instances for low-traffic cost control."
  default     = 2
}
