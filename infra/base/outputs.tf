output "project_id" {
  value = var.project_id
}

output "project_number" {
  value = data.google_project.current.number
}

output "region" {
  value = var.region
}

output "service_name" {
  value = var.service_name
}

output "vpc_id" {
  value = google_compute_network.crm_vpc.id
}

output "vpc_name" {
  value = google_compute_network.crm_vpc.name
}

output "egress_subnet_name" {
  value = google_compute_subnetwork.cloud_run_egress.name
}

output "artifact_registry_url" {
  description = "Regional Docker Artifact Registry base URL."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.app_images.repository_id}"
}

output "runtime_service_account_email" {
  value = google_service_account.cloud_run_runtime.email
}

output "builder_service_account_email" {
  value = google_service_account.cloud_build_builder.email
}

output "deployer_service_account_email" {
  value = google_service_account.cloud_build_deployer.email
}

output "secret_ids" {
  description = "Secret Manager secret IDs owned by infra/base."
  value = {
    django_secret_key    = google_secret_manager_secret.crm["django_secret_key"].secret_id
    db_password          = google_secret_manager_secret.crm["db_password"].secret_id
    field_encryption_key = google_secret_manager_secret.crm["field_encryption_key"].secret_id
  }
}

output "allowed_workspace_domain" {
  value = var.allowed_workspace_domain
}

output "initial_admin_emails" {
  value = var.initial_admin_emails
}

output "break_glass_admin_emails" {
  value = length(var.break_glass_admin_emails) > 0 ? var.break_glass_admin_emails : var.initial_admin_emails
}

output "google_groups_rbac_enabled" {
  value = var.google_groups_rbac_enabled
}

output "google_role_groups" {
  value = var.google_role_groups
}

output "google_groups_cache_ttl_seconds" {
  value = var.google_groups_cache_ttl_seconds
}

output "iap_authorized_members" {
  value = var.iap_authorized_members
}
