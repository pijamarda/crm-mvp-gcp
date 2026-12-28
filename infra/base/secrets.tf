# Persistent Secret Manager secrets owned by infra/base so keys survive infra/runtime teardown/recreate.

resource "random_password" "django_secret_key" {
  length  = 64
  special = true
}

resource "random_password" "db_password" {
  length           = 32
  special          = true
  override_special = "!#$%&*()-_=+[]{}<>:?"
}

# Generate a valid 32-byte URL-safe base64 Fernet encryption key for SEPA IBAN field encryption
resource "random_bytes" "iban_fernet_key" {
  length = 32
}

locals {
  fernet_key_urlsafe = replace(replace(random_bytes.iban_fernet_key.base64, "+", "-"), "/", "_")

  managed_secrets = {
    django_secret_key    = "${var.service_name}-django-secret-key"
    db_password          = "${var.service_name}-db-password"
    field_encryption_key = "${var.service_name}-field-encryption-key"
  }
}

resource "google_secret_manager_secret" "crm" {
  for_each  = local.managed_secrets
  secret_id = each.value

  replication {
    auto {}
  }

  depends_on = [google_project_service.required]
}

resource "google_secret_manager_secret_version" "django_secret_key" {
  secret      = google_secret_manager_secret.crm["django_secret_key"].id
  secret_data = random_password.django_secret_key.result

  lifecycle {
    ignore_changes = [secret_data]
  }
}

resource "google_secret_manager_secret_version" "db_password" {
  secret      = google_secret_manager_secret.crm["db_password"].id
  secret_data = random_password.db_password.result

  lifecycle {
    ignore_changes = [secret_data]
  }
}

resource "google_secret_manager_secret_version" "field_encryption_key" {
  secret      = google_secret_manager_secret.crm["field_encryption_key"].id
  secret_data = local.fernet_key_urlsafe

  lifecycle {
    ignore_changes = [secret_data]
  }
}
