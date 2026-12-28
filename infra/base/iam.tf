# 1. Dedicated least-privilege runtime service account for Cloud Run service & jobs
resource "google_service_account" "cloud_run_runtime" {
  account_id   = "${var.service_name}-runtime"
  display_name = "School CRM Cloud Run Runtime SA (Least Privilege)"

  depends_on = [google_project_service.required]
}

# Scoped per-secret access (never project-wide secretAccessor)
resource "google_secret_manager_secret_iam_member" "runtime_secret_access" {
  for_each  = google_secret_manager_secret.crm
  project   = var.project_id
  secret_id = each.value.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.cloud_run_runtime.email}"
}

resource "google_project_iam_member" "runtime_roles" {
  for_each = toset([
    "roles/logging.logWriter",
    "roles/monitoring.metricWriter",
    "roles/cloudsql.client",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.cloud_run_runtime.email}"
}

# 2. Dedicated Cloud Build deployer service account for CI/CD & on-demand demo FinOps pipelines
resource "google_service_account" "cloud_build_deployer" {
  account_id   = "${var.service_name}-deployer"
  display_name = "School CRM Cloud Build Pipeline Deployer SA"

  depends_on = [google_project_service.required]
}

resource "google_project_iam_member" "deployer_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/cloudsql.admin",
    "roles/iap.admin",
    "roles/logging.logWriter",
    "roles/run.admin",
    "roles/secretmanager.secretAccessor",
    "roles/compute.networkViewer",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.cloud_build_deployer.email}"
}

# Allow deployer SA to attach the runtime SA to Cloud Run services & jobs
resource "google_service_account_iam_member" "deployer_act_as_runtime" {
  service_account_id = google_service_account.cloud_run_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.cloud_build_deployer.email}"
}

# Allow deployer SA to read/write OpenTofu remote state bucket
resource "google_storage_bucket_iam_member" "deployer_state_access" {
  bucket = var.state_bucket_name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.cloud_build_deployer.email}"
}
