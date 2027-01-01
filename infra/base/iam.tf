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

# 2. Dedicated least-privilege Cloud Build builder SA for automatic build-app pushes (zero secret/state/admin access)
resource "google_service_account" "cloud_build_builder" {
  account_id   = "${var.service_name}-builder"
  display_name = "School CRM Cloud Build App Builder SA (Build & Push Only)"

  depends_on = [google_project_service.required]
}

resource "google_project_iam_member" "builder_roles" {
  for_each = toset([
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.cloud_build_builder.email}"
}

# 3. Dedicated Cloud Build deployer SA for manual on-demand demo FinOps pipelines (demo-up / demo-down / sql-pause / sql-resume)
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
    "roles/compute.networkViewer",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.cloud_build_deployer.email}"
}

# Deployer only ever reads db_password during infra/runtime apply (never django_secret_key or field_encryption_key)
resource "google_secret_manager_secret_iam_member" "deployer_db_password_access" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.crm["db_password"].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.cloud_build_deployer.email}"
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
