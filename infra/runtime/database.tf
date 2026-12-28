# Random suffix guarantees demo-down -> demo-up never hits GCP's 7-day Cloud SQL instance name lock.
resource "random_id" "sql_suffix" {
  byte_length = 4
}

resource "google_sql_database_instance" "postgres" {
  name                = "${local.service_name}-pg-${random_id.sql_suffix.hex}"
  database_version    = "POSTGRES_16"
  region              = local.region
  deletion_protection = var.db_deletion_protection

  settings {
    tier              = var.db_tier
    edition           = "ENTERPRISE"
    activation_policy = var.db_activation_policy
    availability_type = "ZONAL"
    disk_type         = "PD_SSD"
    disk_size         = 10
    disk_autoresize   = true

    ip_configuration {
      ipv4_enabled    = false # Strictly Private IP only — zero public internet exposure
      private_network = local.vpc_id
      ssl_mode        = "ENCRYPTED_ONLY"
    }

    backup_configuration {
      enabled                        = true
      start_time                     = "03:00"
      point_in_time_recovery_enabled = false
      backup_retention_settings {
        retained_backups = 7
      }
    }

    insights_config {
      query_insights_enabled = false
    }
  }
}

resource "google_sql_database" "crm" {
  name     = "school_crm"
  instance = google_sql_database_instance.postgres.name
}

resource "google_sql_user" "crm" {
  name     = "school_crm"
  instance = google_sql_database_instance.postgres.name
  password = data.google_secret_manager_secret_version_access.db_password.secret_data
}
