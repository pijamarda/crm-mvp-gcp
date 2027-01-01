locals {
  deterministic_run_host = "${local.service_name}-${local.project_number}.${local.region}.run.app"

  shared_plain_env = {
    DEBUG                           = "False"
    AUTH_MODE                       = "iap"
    ALLOWED_HOSTS                   = "${local.deterministic_run_host},.a.run.app,127.0.0.1,localhost"
    CSRF_TRUSTED_ORIGINS            = "https://${local.deterministic_run_host},https://*.a.run.app"
    ALLOWED_WORKSPACE_DOMAIN        = local.allowed_workspace_domain
    INITIAL_ADMIN_EMAILS            = join(",", local.initial_admin_emails)
    BREAK_GLASS_ADMIN_EMAILS        = join(",", local.break_glass_admin_emails)
    GOOGLE_GROUPS_RBAC_ENABLED      = local.google_groups_rbac_enabled ? "True" : "False"
    GOOGLE_GROUP_ADMIN              = local.google_role_groups.admin
    GOOGLE_GROUP_TREASURER          = local.google_role_groups.treasurer
    GOOGLE_GROUP_COORDINATOR        = local.google_role_groups.coordinator
    GOOGLE_GROUP_VIEWER             = local.google_role_groups.viewer
    GOOGLE_GROUPS_CACHE_TTL_SECONDS = tostring(local.google_groups_cache_ttl_seconds)
    IAP_EXPECTED_AUDIENCE           = local.iap_expected_audience
    DB_HOST                         = google_sql_database_instance.postgres.private_ip_address
    DB_PORT                         = "5432"
    DB_NAME                         = google_sql_database.crm.name
    DB_USER                         = google_sql_user.crm.name
    DB_SSLMODE                      = "require"
  }

  shared_secret_env = {
    DJANGO_SECRET_KEY     = local.secret_ids.django_secret_key
    DB_PASSWORD           = local.secret_ids.db_password
    FIELD_ENCRYPTION_KEYS = local.secret_ids.field_encryption_key
  }
}

# Serverless Cloud Run v2 Web Service with Direct IAP (zero VMs, zero Load Balancer, scale-to-zero)
resource "google_cloud_run_v2_service" "crm" {
  name                = local.service_name
  location            = local.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  iap_enabled         = true
  deletion_protection = false

  template {
    service_account = local.runtime_sa_email

    scaling {
      min_instance_count = 0
      max_instance_count = var.max_instance_count
    }

    # Direct VPC Egress to Private Cloud SQL — zero Serverless VPC Access Connector VMs
    vpc_access {
      network_interfaces {
        network    = local.vpc_name
        subnetwork = local.egress_subnet_name
      }
      egress = "PRIVATE_RANGES_ONLY"
    }

    containers {
      image = local.container_image

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      dynamic "env" {
        for_each = local.shared_plain_env
        content {
          name  = env.key
          value = env.value
        }
      }

      dynamic "env" {
        for_each = local.shared_secret_env
        content {
          name = env.key
          value_source {
            secret_key_ref {
              secret  = env.value
              version = "latest"
            }
          }
        }
      }

      startup_probe {
        http_get {
          path = "/healthz"
          port = 8080
        }
        initial_delay_seconds = 3
        period_seconds        = 5
        failure_threshold     = 12
      }

      liveness_probe {
        http_get {
          path = "/healthz"
          port = 8080
        }
        period_seconds    = 30
        failure_threshold = 3
      }
    }
  }
}

# Serverless Cloud Run Job: Django database migrations (no bastion VM or SSH)
resource "google_cloud_run_v2_job" "migrate" {
  name                = "${local.service_name}-migrate"
  location            = local.region
  deletion_protection = false

  template {
    template {
      service_account = local.runtime_sa_email
      max_retries     = 1
      timeout         = "300s"

      vpc_access {
        network_interfaces {
          network    = local.vpc_name
          subnetwork = local.egress_subnet_name
        }
        egress = "PRIVATE_RANGES_ONLY"
      }

      containers {
        image   = local.container_image
        command = ["python", "manage.py", "migrate", "--noinput"]

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        dynamic "env" {
          for_each = local.shared_plain_env
          content {
            name  = env.key
            value = env.value
          }
        }

        dynamic "env" {
          for_each = local.shared_secret_env
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value
                version = "latest"
              }
            }
          }
        }
      }
    }
  }
}

# Serverless Cloud Run Job: Idempotent synthetic demo data seeding
resource "google_cloud_run_v2_job" "seed" {
  name                = "${local.service_name}-seed"
  location            = local.region
  deletion_protection = false

  template {
    template {
      service_account = local.runtime_sa_email
      max_retries     = 1
      timeout         = "300s"

      vpc_access {
        network_interfaces {
          network    = local.vpc_name
          subnetwork = local.egress_subnet_name
        }
        egress = "PRIVATE_RANGES_ONLY"
      }

      containers {
        image   = local.container_image
        command = ["python", "manage.py", "seed_demo_data"]

        resources {
          limits = {
            cpu    = "1"
            memory = "512Mi"
          }
        }

        dynamic "env" {
          for_each = local.shared_plain_env
          content {
            name  = env.key
            value = env.value
          }
        }

        dynamic "env" {
          for_each = local.shared_secret_env
          content {
            name = env.key
            value_source {
              secret_key_ref {
                secret  = env.value
                version = "latest"
              }
            }
          }
        }
      }
    }
  }
}
