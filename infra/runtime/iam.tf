# ONLY the Google Cloud IAP service agent may invoke Cloud Run directly (NEVER allUsers).
resource "google_cloud_run_v2_service_iam_member" "iap_invoker" {
  project  = google_cloud_run_v2_service.crm.project
  location = google_cloud_run_v2_service.crm.location
  name     = google_cloud_run_v2_service.crm.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:service-${local.project_number}@gcp-sa-iap.iam.gserviceaccount.com"
}

# Restrict Google Workspace access through Direct IAP to explicitly configured principals.
resource "google_iap_web_cloud_run_service_iam_member" "workspace_access" {
  for_each               = toset(local.iap_authorized_members)
  project                = google_cloud_run_v2_service.crm.project
  location               = google_cloud_run_v2_service.crm.location
  cloud_run_service_name = google_cloud_run_v2_service.crm.name
  role                   = "roles/iap.httpsResourceAccessor"
  member                 = each.value
}
