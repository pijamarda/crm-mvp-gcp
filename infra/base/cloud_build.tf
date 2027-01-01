# Optional Google Cloud Build 2nd-gen GitHub triggers (enable after connecting GitHub App in GCP Console).

locals {
  build_only_substitutions = {
    _REGION       = var.region
    _SERVICE_NAME = var.service_name
    _AR_REPO      = google_artifact_registry_repository.app_images.repository_id
  }

  common_substitutions = {
    _REGION                   = var.region
    _SERVICE_NAME             = var.service_name
    _AR_REPO                  = google_artifact_registry_repository.app_images.repository_id
    _TF_STATE_BUCKET          = var.state_bucket_name
    _ALLOWED_WORKSPACE_DOMAIN = var.allowed_workspace_domain
    _INITIAL_ADMIN_EMAILS     = join(",", var.initial_admin_emails)
    _IAP_AUTHORIZED_MEMBERS   = join(",", var.iap_authorized_members)
  }

  manual_lifecycle_triggers = {
    "demo-up" = {
      description = "Spin up infra/runtime (Cloud SQL + Cloud Run Direct IAP), run migrations & seed fake data"
      filename    = "pipelines/cloudbuild-demo-up.yaml"
    }
    "demo-down" = {
      description = "Destroy infra/runtime ONLY (Cloud SQL + Cloud Run) to keep idle cost ~0.20 EUR/month"
      filename    = "pipelines/cloudbuild-demo-down.yaml"
    }
    "sql-pause" = {
      description = "Pause Cloud SQL compute (activation-policy=NEVER, ~1.70 EUR/mo disk-only, keeps data)"
      filename    = "pipelines/cloudbuild-sql-pause.yaml"
    }
    "sql-resume" = {
      description = "Resume paused Cloud SQL instance (activation-policy=ALWAYS, ~1-2 min wake)"
      filename    = "pipelines/cloudbuild-sql-resume.yaml"
    }
  }
}

resource "google_cloudbuild_trigger" "build_app" {
  count           = var.enable_github_triggers ? 1 : 0
  name            = "${var.service_name}-build-app"
  location        = var.region
  description     = "Run Django tests, build single-container image, and push to Artifact Registry"
  service_account = google_service_account.cloud_build_builder.id
  filename        = "pipelines/cloudbuild-build.yaml"
  substitutions   = local.build_only_substitutions

  repository_event_config {
    repository = var.github_repository_resource
    push {
      branch = var.github_branch_regex
    }
  }

  depends_on = [google_project_service.required]
}

resource "google_cloudbuild_trigger" "lifecycle" {
  for_each        = var.enable_github_triggers ? local.manual_lifecycle_triggers : {}
  name            = "${var.service_name}-${each.key}"
  location        = var.region
  description     = each.value.description
  service_account = google_service_account.cloud_build_deployer.id
  substitutions   = local.common_substitutions

  source_to_build {
    repository = var.github_repository_resource
    ref        = "refs/heads/main"
    repo_type  = "GITHUB"
  }

  git_file_source {
    path       = each.value.filename
    repository = var.github_repository_resource
    revision   = "refs/heads/main"
    repo_type  = "GITHUB"
  }

  depends_on = [google_project_service.required]
}
