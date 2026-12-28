output "cloud_run_url" {
  description = "HTTPS URL of the Direct IAP-protected Cloud Run service."
  value       = google_cloud_run_v2_service.crm.uri
}

output "iap_expected_audience" {
  description = "Expected X-Goog-IAP-JWT-Assertion audience verified by Django."
  value       = local.iap_expected_audience
}

output "cloud_sql_instance_name" {
  description = "Active Cloud SQL PostgreSQL instance name (used by sql-pause / sql-resume pipelines)."
  value       = google_sql_database_instance.postgres.name
}

output "migrate_job_name" {
  description = "Serverless Cloud Run Job name for Django database migrations."
  value       = google_cloud_run_v2_job.migrate.name
}

output "seed_job_name" {
  description = "Serverless Cloud Run Job name for idempotent synthetic demo seeding."
  value       = google_cloud_run_v2_job.seed.name
}
