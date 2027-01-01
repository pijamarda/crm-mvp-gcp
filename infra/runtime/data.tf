data "terraform_remote_state" "base" {
  backend = "gcs"
  config = {
    bucket = var.state_bucket_name
    prefix = var.base_state_prefix
  }
}

data "google_secret_manager_secret_version_access" "db_password" {
  project = var.project_id
  secret  = data.terraform_remote_state.base.outputs.secret_ids.db_password
  version = "latest"
}

locals {
  project_number                  = data.terraform_remote_state.base.outputs.project_number
  region                          = data.terraform_remote_state.base.outputs.region
  service_name                    = data.terraform_remote_state.base.outputs.service_name
  vpc_id                          = data.terraform_remote_state.base.outputs.vpc_id
  vpc_name                        = data.terraform_remote_state.base.outputs.vpc_name
  egress_subnet_name              = data.terraform_remote_state.base.outputs.egress_subnet_name
  artifact_registry_url           = data.terraform_remote_state.base.outputs.artifact_registry_url
  runtime_sa_email                = data.terraform_remote_state.base.outputs.runtime_service_account_email
  secret_ids                      = data.terraform_remote_state.base.outputs.secret_ids
  allowed_workspace_domain        = data.terraform_remote_state.base.outputs.allowed_workspace_domain
  initial_admin_emails            = try(data.terraform_remote_state.base.outputs.initial_admin_emails, [])
  break_glass_admin_emails        = try(data.terraform_remote_state.base.outputs.break_glass_admin_emails, local.initial_admin_emails)
  google_groups_rbac_enabled      = try(data.terraform_remote_state.base.outputs.google_groups_rbac_enabled, false)
  google_role_groups              = try(data.terraform_remote_state.base.outputs.google_role_groups, { admin = "", treasurer = "", coordinator = "", viewer = "" })
  google_groups_cache_ttl_seconds = try(data.terraform_remote_state.base.outputs.google_groups_cache_ttl_seconds, 60)
  iap_authorized_members          = data.terraform_remote_state.base.outputs.iap_authorized_members

  container_image       = "${local.artifact_registry_url}/${local.service_name}:${var.image_tag}"
  iap_expected_audience = "/projects/${local.project_number}/locations/${local.region}/services/${local.service_name}"
}
