# Regional Docker Artifact Registry with cleanup policy to stay within free tier (< 0.5 GB)
resource "google_artifact_registry_repository" "app_images" {
  location      = var.region
  repository_id = "${var.service_name}-repo"
  description   = "Single-container Django + HTMX + Tailwind CRM images"
  format        = "DOCKER"

  cleanup_policies {
    id     = "keep-recent-versions"
    action = "KEEP"
    most_recent_versions {
      keep_count = 5
    }
  }

  cleanup_policies {
    id     = "delete-old-untagged"
    action = "DELETE"
    condition {
      tag_state  = "UNTAGGED"
      older_than = "604800s" # 7 days
    }
  }

  depends_on = [google_project_service.required]
}
