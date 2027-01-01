variable "project_id" {
  type        = string
  description = "Google Cloud Project ID."
}

variable "region" {
  type        = string
  description = "GCP region (e.g., europe-southwest1 for Madrid or europe-west1 for Belgium)."
  default     = "europe-southwest1"
}

variable "service_name" {
  type        = string
  description = "Base name for CRM resources and Cloud Run service."
  default     = "school-crm"
}

variable "vpc_subnet_cidr" {
  type        = string
  description = "CIDR range for the regional Direct VPC Egress subnet."
  default     = "10.20.0.0/24"
}

variable "state_bucket_name" {
  type        = string
  description = "GCS bucket storing OpenTofu remote state for infra/base and infra/runtime."
}

variable "allowed_workspace_domain" {
  type        = string
  description = "Google Workspace domain allowed to sign in (e.g., school.org)."
}

variable "initial_admin_emails" {
  type        = list(string)
  description = "Legacy bootstrap admin email(s) used when google_groups_rbac_enabled = false."
  default     = []
}

variable "break_glass_admin_emails" {
  type        = list(string)
  description = "Emergency break-glass Workspace admin email(s) that retain Admin access if Google Groups sync fails or groups are misconfigured."
  default     = []
}

variable "google_groups_rbac_enabled" {
  type        = bool
  description = "Use Google Workspace Groups (via Cloud Identity API) as the single source of truth for CRM roles."
  default     = true
}

variable "google_role_groups" {
  type = object({
    admin       = string
    treasurer   = string
    coordinator = string
    viewer      = string
  })
  description = "Google Group emails mapped to CRM roles (Admin, Treasurer, Coordinator, Viewer)."
  default = {
    admin       = ""
    treasurer   = ""
    coordinator = ""
    viewer      = ""
  }
}

variable "google_groups_cache_ttl_seconds" {
  type        = number
  description = "In-memory TTL (seconds) for caching Cloud Identity group memberships on Cloud Run."
  default     = 60
}

variable "iap_authorized_members" {
  type        = list(string)
  description = "IAM principals allowed through Cloud Run Direct IAP (e.g., role Google Groups + break-glass admin)."
}

variable "enable_github_triggers" {
  type        = bool
  description = "Enable Google Cloud Build 2nd-gen GitHub triggers after linking your GitHub repo in GCP Console."
  default     = false
}

variable "github_repository_resource" {
  type        = string
  description = "Full 2nd-gen Cloud Build repository resource path (projects/<project>/locations/<region>/connections/<conn>/repositories/<repo>)."
  default     = ""
}

variable "github_branch_regex" {
  type        = string
  description = "Branch regex for build-app trigger."
  default     = "^main$"
}
