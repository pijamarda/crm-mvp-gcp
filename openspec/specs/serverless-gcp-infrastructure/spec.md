# serverless-gcp-infrastructure Specification

## Purpose

Defines the all-serverless, two-stack Google Cloud Platform infrastructure under `infra/base/` and `infra/runtime/` using OpenTofu, plus Google Cloud Build lifecycle pipelines under `pipelines/` to spin Cloud SQL and the demo runtime up, pause/resume, or tear down on demand while keeping idle costs under 5 EUR/month and provisioning zero virtual machines.

## Requirements

### Requirement: Zero-VM serverless compute on Cloud Run v2
The OpenTofu configuration in `infra/` SHALL deploy the CRM web application on Google Cloud Run v2 with scale-to-zero (`min_instance_count = 0`), bounded concurrency/max instances for low-traffic cost control, and MUST NOT provision any Compute Engine VMs, bastion hosts, or Serverless VPC Access Connector VMs.

#### Scenario: OpenTofu configuration contains zero VM resources
- **WHEN** an operator inspects or runs `tofu validate` and `tofu plan` on `infra/`
- **THEN** the plan provisions a `google_cloud_run_v2_service` configured with `min_instance_count = 0` and provisions zero `google_compute_instance` and zero `google_vpc_access_connector` resources

### Requirement: Cloud Run Direct IAP perimeter for Google Workspace
The OpenTofu configuration SHALL enable Direct Identity-Aware Proxy (`iap_enabled = true`) on the Cloud Run v2 service without an External HTTPS Load Balancer, MUST NOT grant `roles/run.invoker` to `allUsers`, and SHALL restrict invocation to the IAP service agent while granting `roles/iap.httpsResourceAccessor` strictly to configured Google Workspace principals.

#### Scenario: Only IAP service agent can invoke Cloud Run directly
- **WHEN** `infra/` IAM bindings are applied
- **THEN** `allUsers` and `allAuthenticatedUsers` have no `roles/run.invoker` binding on the Cloud Run service, while `service-<project_number>@gcp-sa-iap.iam.gserviceaccount.com` holds `roles/run.invoker`

#### Scenario: Authorized Workspace groups and break-glass admin receive IAP access
- **WHEN** `var.iap_authorized_members` includes the four CRM role Google Groups and any configured break-glass admin user (e.g., `group:crm-admins@school.org` and `user:admin@school.org`)
- **THEN** OpenTofu binds `roles/iap.httpsResourceAccessor` on the Cloud Run IAP web resource to those exact principals so emergency recovery remains reachable across the IAP edge

### Requirement: Automatic IAP audience injection into Cloud Run
The OpenTofu configuration SHALL compute and inject the expected Cloud Run Direct IAP JWT audience (`/projects/<project_number>/locations/<region>/services/<service_name>`) into the Cloud Run service and job environment variables.

#### Scenario: Expected audience matches deployed Cloud Run resource
- **WHEN** the Cloud Run service is provisioned by `infra/runtime/`
- **THEN** `IAP_EXPECTED_AUDIENCE` matches the numeric project number, region, and service name of the deployed Cloud Run service

### Requirement: Cloud Identity API and Google Groups RBAC configuration
The OpenTofu configuration SHALL enable `cloudidentity.googleapis.com` in `infra/base/` and propagate Google Groups RBAC settings (`GOOGLE_GROUPS_RBAC_ENABLED`, `GOOGLE_GROUP_*`, `GOOGLE_GROUPS_CACHE_TTL_SECONDS`, and `BREAK_GLASS_ADMIN_EMAILS`) from `infra/base/` remote state into Cloud Run without service account key files.

#### Scenario: Role groups and break-glass settings propagate via remote state
- **WHEN** `infra/runtime/` is applied after `infra/base/`
- **THEN** `cloudidentity.googleapis.com` is enabled and Cloud Run receives all configured `GOOGLE_GROUP_*`, cache TTL, and `BREAK_GLASS_ADMIN_EMAILS` environment variables using keyless runtime ADC

### Requirement: Private-only Cloud SQL PostgreSQL with Direct VPC Egress
The OpenTofu configuration SHALL provision a custom VPC, regional subnet, Private Services Access peering, and a Cloud SQL PostgreSQL instance with public IPv4 disabled (`ipv4_enabled = false`), SSL/TLS required, automated backups enabled, and deletion protection configurable, connected to Cloud Run services and jobs via Direct VPC Egress (`PRIVATE_RANGES_ONLY`).

#### Scenario: Database has no public internet exposure
- **WHEN** the Cloud SQL instance is provisioned by `infra/`
- **THEN** `ipv4_enabled` is `false`, `ssl_mode` requires encrypted connections, and the database is reachable exclusively over the private VPC network via Direct VPC Egress

### Requirement: Serverless Cloud Run Jobs for migrations and demo seeding
The OpenTofu configuration SHALL define dedicated `google_cloud_run_v2_job` resources (attached to the same Direct VPC Egress subnet, runtime service account, and secrets) to execute Django database migrations (`manage.py migrate`) and optional synthetic demo seeding (`manage.py seed_demo_data`) without any bastion VM or SSH access.

#### Scenario: Database migrations run serverlessly
- **WHEN** an operator triggers the Cloud Run migration job after deploying a new container image
- **THEN** the job connects privately to Cloud SQL over Direct VPC Egress, executes `python manage.py migrate --noinput`, and terminates with zero persistent compute left running

### Requirement: Secret Manager integration for sensitive configuration
The OpenTofu configuration SHALL store all sensitive application credentials (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `FIELD_ENCRYPTION_KEY`) in Google Cloud Secret Manager and mount them into Cloud Run services and jobs via secret references rather than plaintext environment variables.

#### Scenario: Secrets are never embedded in plaintext Cloud Run env vars or committed files
- **WHEN** `infra/` is inspected and validated
- **THEN** sensitive values are injected via Secret Manager `value_source.secret_key_ref`, `terraform.tfvars` and `.env` files are gitignored, and only a sanitized `terraform.tfvars.example` is tracked in git

### Requirement: Dedicated least-privilege Cloud Run service account
The OpenTofu configuration SHALL create a dedicated runtime service account for Cloud Run (never using the default Compute Engine service account) and grant only minimal required IAM roles, scoping `roles/secretmanager.secretAccessor` per individual secret.

#### Scenario: Runtime service account follows least privilege
- **WHEN** `infra/` IAM resources are inspected
- **THEN** Cloud Run services and jobs run as the dedicated CRM runtime service account with secret access scoped per secret and no project-wide `roles/editor` or `roles/owner` bindings

### Requirement: Artifact Registry and clean OpenTofu modularity
The OpenTofu configuration under `infra/` SHALL provision a regional Docker Artifact Registry repository with cleanup policies to cap storage costs, declare pinned provider version constraints compatible with OpenTofu (`>= 1.6`), and expose clear outputs (Cloud Run URL, IAP expected audience, Artifact Registry repository URL, migration/seed job names) along with remote GCS backend configuration guidance.

#### Scenario: OpenTofu formatting and validation pass cleanly
- **WHEN** an operator runs `tofu fmt -check -recursive` and `tofu validate` in `infra/base/` and `infra/runtime/`
- **THEN** both commands succeed with zero errors and output all required deployment references

### Requirement: Two-stack OpenTofu separation for low-cost demo teardown
The OpenTofu configuration SHALL separate always-on near-zero-cost foundation resources (`infra/base/`: APIs, VPC, subnet, Private Services Access, Artifact Registry, Secret Manager, Service Accounts, Cloud Build triggers) from ephemeral billable runtime resources (`infra/runtime/`: Cloud SQL PostgreSQL, Cloud Run v2 service, Cloud Run Jobs), wiring outputs across stacks via remote GCS state.

#### Scenario: Destroying the runtime stack preserves foundation and secrets
- **WHEN** an operator runs `tofu destroy` on `infra/runtime/`
- **THEN** Cloud SQL PostgreSQL and Cloud Run resources are deleted so idle billing drops below 5 EUR/month, while the VPC, Artifact Registry image, Secret Manager encryption keys, and Cloud Build triggers in `infra/base/` remain intact

### Requirement: Collision-free Cloud SQL recreation naming
The `infra/runtime/` OpenTofu stack MUST generate a random suffix for the Cloud SQL instance name so repeated destroy-and-recreate cycles never fail due to Google Cloud's 7-day Cloud SQL instance name reservation window.

#### Scenario: Recreating runtime stack after teardown succeeds immediately
- **WHEN** an operator tears down `infra/runtime/` and immediately applies `infra/runtime/` again
- **THEN** OpenTofu generates a new Cloud SQL instance name suffix and provisions a fresh instance without hitting a name-already-used conflict

### Requirement: Google Cloud Build pipelines for build and on-demand demo lifecycle
The repository SHALL define Cloud Build pipelines under `pipelines/` (`build`, `demo-up`, `demo-down`, `sql-pause`, `sql-resume`) runnable via GitHub triggers in `infra/base/` and `gcloud builds submit`, separating a build-only `school-crm-builder` SA (zero Secret Manager or state access) for automatic `build-app` runs from `school-crm-deployer` (scoped strictly to the `db_password` secret).

#### Scenario: Demo-up pipeline provisions SQL, migrates, and seeds synthetic data
- **WHEN** an operator triggers the `demo-up` Cloud Build pipeline
- **THEN** Cloud Build runs `tofu apply` on `infra/runtime/`, executes the serverless `migrate` Cloud Run Job, executes the `seed` Cloud Run Job, and prints the IAP-protected Cloud Run service URL

#### Scenario: Demo-down pipeline tears down only the ephemeral runtime stack
- **WHEN** an operator triggers the `demo-down` Cloud Build pipeline
- **THEN** Cloud Build runs `tofu destroy` exclusively on `infra/runtime/`, leaving `infra/base/` intact

#### Scenario: SQL pause and resume pipelines toggle Cloud SQL activation policy
- **WHEN** an operator triggers `sql-pause` and later `sql-resume` in Cloud Build
- **THEN** Cloud Build patches the active Cloud SQL instance activation policy to `NEVER` (halting compute charges while preserving data) and back to `ALWAYS` for subsequent demos

#### Scenario: Automatic build-app trigger runs under a build-only service account without secret or state access
- **WHEN** `infra/base/` IAM and Cloud Build trigger resources are inspected
- **THEN** `build-app` executes as `school-crm-builder` with only `roles/artifactregistry.writer` and `roles/logging.logWriter`, and `school-crm-deployer` holds `roles/secretmanager.secretAccessor` only on the `db_password` secret
