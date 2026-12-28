# Design

## Context

See `proposal.md` for motivation and scope, and `specs/*/spec.md` for behavioral and security requirements.

This is a greenfield repository structured into four top-level directories:
- `openspec/` — OpenSpec spec-driven planning and change tracking
- `infra/` — Split-stack OpenTofu (`>= 1.6`) IaC targeting Google Cloud Platform (`infra/base/` always-on foundation + `infra/runtime/` ephemeral demo stack)
- `pipelines/` — Google Cloud Build YAML definitions for app builds and on-demand SQL/demo lifecycle
- `app/` — Single-container Django + HTMX + Tailwind CSS web application (plus local `docker-compose.yml`)

Key platform constraints:
- **100% serverless compute** (Cloud Run v2 scale-to-zero, Cloud Run Jobs for DB migrations/seeding, Direct VPC Egress — zero Compute Engine VMs and zero Serverless VPC Access Connector VMs).
- **Very low expected traffic & sub-€5/month idle FinOps**: Cloud SQL is the only component exceeding €5/month when running continuously, so it is isolated in `infra/runtime/` for 1-click destroy/recreate (`demo-down`/`demo-up`) and fast pause/resume (`sql-pause`/`sql-resume`) via Google Cloud Build.
- **Sensitive personal and SEPA/IBAN banking data**, requiring defense-in-depth across network, identity, database, application, and audit layers.

## Goals / Non-Goals

**Goals:**
- Deliver a clean, demonstrable, security-hardened MVP runnable both locally (via Docker Compose with synthetic data) and on GCP (via OpenTofu + Cloud Run).
- Keep operational overhead near zero: one container image, managed Postgres, managed secrets, edge Workspace auth via Direct IAP, and built-in Django migrations/Admin.
- Make security controls visibly demonstrable during a live MVP walkthrough (role switching in dev, masked IBANs, audited reveal, blocked unauthorized actions, private-only DB in OpenTofu).

**Non-Goals:**
- High-availability multi-region active-active failover (single-region Cloud SQL zonal instance with automated daily backups is appropriate for an internal low-traffic school MVP).
- Direct bank API integration, automated SEPA pain.008 XML submission, or outbound email delivery.
- Custom frontend SPA build pipeline (React/Vite/Node runtime server).

## High-Level Architecture

```mermaid
flowchart LR
    GitHub["GitHub Private Repo<br/>(Code Storage, €0/mo)"] -->|"2nd-gen Trigger"| CB["Google Cloud Build<br/>build-app / demo-up / demo-down<br/>sql-pause / sql-resume"]
    CB -->|"Push Image"| AR["Artifact Registry<br/>(infra/base, €0/mo)"]
    CB -->|"tofu apply/destroy<br/>infra/runtime"| SQL["Cloud SQL PostgreSQL 16<br/>(Private IP Only, TLS Required)"]
    CB -->|"Execute Jobs"| Jobs["Cloud Run Jobs<br/>(migrate / seed_demo_data)"]

    Staff["School Staff<br/>(Google Workspace)"] -->|HTTPS| IAP["Cloud Run Direct IAP<br/>(Workspace IAM Edge)"]
    IAP -->|"Signed X-Goog-IAP-JWT-Assertion"| CR["Cloud Run v2 Service<br/>Django + HTMX + Tailwind<br/>(min=0, non-root container)"]
    CR -->|"Direct VPC Egress<br/>(PRIVATE_RANGES_ONLY)"| SQL
    Jobs -->|"Direct VPC Egress"| SQL
    SM["GCP Secret Manager<br/>(infra/base, ~€0.18/mo)"] -.->|"Env Secret Refs"| CR
    SM -.->|"Env Secret Refs"| Jobs
    AR -.-> CR
    AR -.-> Jobs
```

## Repository Structure

```text
.
├── openspec/
│   ├── config.yaml
│   ├── specs/
│   └── changes/school-crm-mvp/
├── infra/
│   ├── README.md                    # Bootstrap, GitHub/Cloud Build link, IAP setup, FinOps runbook
│   ├── base/                        # Always-on foundation (~€0.20/month idle)
│   │   ├── versions.tf              # OpenTofu >= 1.6, hashicorp/google >= 6.x
│   │   ├── backend.tf.example       # GCS remote state (prefix: school-crm/base)
│   │   ├── variables.tf
│   │   ├── outputs.tf               # Consumed by infra/runtime via terraform_remote_state
│   │   ├── apis.tf                  # Required GCP service APIs (incl. Cloud Build)
│   │   ├── network.tf               # Custom VPC, regional /24 subnet, Private Services Access
│   │   ├── registry.tf              # Regional Artifact Registry + cleanup policy
│   │   ├── secrets.tf               # Persistent Secret Manager secrets (DJANGO_SECRET_KEY, DB_PASSWORD, FIELD_ENCRYPTION_KEY)
│   │   ├── iam.tf                   # Least-privilege Cloud Run runtime SA + Cloud Build deployer SA
│   │   ├── cloud_build.tf           # Optional GitHub 2nd-gen triggers for build/demo-up/demo-down/sql-pause/sql-resume
│   │   └── terraform.tfvars.example
│   └── runtime/                     # Ephemeral on-demand demo stack (€0/mo destroyed; ~€1.70/mo paused)
│       ├── versions.tf
│       ├── backend.tf.example       # GCS remote state (prefix: school-crm/runtime)
│       ├── data.tf                  # terraform_remote_state reading infra/base outputs
│       ├── variables.tf
│       ├── outputs.tf               # Cloud Run URL, IAP audience, SQL instance name, Job names
│       ├── database.tf              # Cloud SQL Postgres 16 (Private IP, random_id suffix, configurable activation_policy)
│       ├── cloud_run.tf             # Cloud Run v2 Service (Direct IAP, min=0) + migrate & seed Jobs
│       ├── iam.tf                   # IAP service agent run.invoker + Workspace httpsResourceAccessor
│       └── terraform.tfvars.example
├── pipelines/
│   ├── cloudbuild-build.yaml        # Run Django tests, build Docker image, push to Artifact Registry
│   ├── cloudbuild-demo-up.yaml      # tofu apply infra/runtime -> run migrate job -> run seed job
│   ├── cloudbuild-demo-down.yaml    # tofu destroy infra/runtime ONLY (tears down SQL + Cloud Run)
│   ├── cloudbuild-sql-pause.yaml    # Patch Cloud SQL activation-policy=NEVER (~€1.70/mo disk only)
│   └── cloudbuild-sql-resume.yaml   # Patch Cloud SQL activation-policy=ALWAYS (~1-2 min wake)
├── app/
│   ├── Dockerfile                   # Multi-stage prod build (Tailwind standalone CLI + Python 3.12 slim, non-root)
│   ├── docker-compose.yml           # Local Postgres 16 + bind-mounted Django runserver + Tailwind --watch
│   ├── .env.example                 # Local dev env template (never commit .env)
│   ├── requirements.txt
│   ├── manage.py
│   ├── config/                      # Django settings (base/dev/prod), URLs, WSGI, security middleware
│   ├── accounts/                    # IAP JWT auth middleware, RBAC groups/permissions, dev persona switcher
│   ├── crm/                         # Guardians, Students, Activities, Enrollments, CSV import, seeder
│   ├── billing/                     # Encrypted SepaMandate, Invoices, InvoiceLines, Payments, SEPA CSV export
│   ├── audit/                       # Append-only AuditLog model, helpers, read-only admin & UI
│   ├── templates/                   # Base layout, Tailwind + HTMX partials, role-aware views
│   └── static/                      # Vendored HTMX JS + compiled Tailwind CSS
├── Makefile                         # Shortcuts: make dev, make seed, make test, make migrate
├── .gitignore
└── README.md
```

## Decisions

### Decision 1: Single-Container Django 5 + HTMX + Tailwind Standalone CLI (with Instant Local Dev Iteration)
- **Choice**: Package production as a single Python 3.12 container running Gunicorn + Django 5 + WhiteNoise for static files, using HTMX (vendored locally—no external CDN dependency for stricter CSP) and Tailwind CSS compiled at Docker build time via the standalone Tailwind binary (no Node.js in the final runtime image). For **fast local GUI iteration**, `app/docker-compose.yml` mounts `./app` live into a Django `runserver` container alongside a lightweight `tailwind` `--watch` watcher container (rebuilding `static/css/app.css` in ~50 ms on save, zero Docker rebuilds) and local PostgreSQL 16. A root `Makefile` exposes `make dev`, `make seed`, `make migrate`, and `make test`. When `DEBUG=True` and no PostgreSQL host is configured, Django also allows a local SQLite fallback for quick Docker-free runs (while `DEBUG=False` strictly requires PostgreSQL).
- **Rationale**: Eliminates frontend/backend split deployment, CORS, and API token plumbing; gives us Django ORM migrations, CSRF/XSS protection, and Django Admin out of the box; keeps production cold starts fast on Cloud Run scale-to-zero while giving <1 second local UI feedback without rebuilding images or pushing to GCP.
- **Alternatives considered**:
  - *Next.js + Prisma*: Strong UI ecosystem, but lacks Django's built-in admin panel and migration ergonomics that the user specifically values.
  - *Django REST Framework + React SPA*: Doubles build/container complexity and adds unnecessary API serialization boilerplate for an internal staff CRM.

### Decision 2: Cloud Run Direct IAP + Cryptographic JWT Verification + Django RBAC
- **Choice**: Enable `iap_enabled = true` directly on `google_cloud_run_v2_service` (no External HTTPS Load Balancer). OpenTofu grants `roles/run.invoker` exclusively to `service-${project_number}@gcp-sa-iap.iam.gserviceaccount.com` (never `allUsers`) and grants `roles/iap.httpsResourceAccessor` to configured Google Workspace members/groups/domain. OpenTofu injects `IAP_EXPECTED_AUDIENCE = "/projects/${project_number}/locations/${region}/services/${service_name}"` and `ALLOWED_WORKSPACE_DOMAIN`. Inside Django, custom authentication middleware verifies `X-Goog-IAP-JWT-Assertion` using `google-auth` (`id_token.verify_token` against `https://www.gstatic.com/iap/verify/public_key-jwt`, strict `iss == "https://cloud.google.com/iap"` and `aud == IAP_EXPECTED_AUDIENCE`), checks the Workspace domain, and maps the verified email to a Django `User` and role group (`Admin`, `Treasurer`, `Coordinator`, `Viewer`).
- **Rationale**: Zero Load Balancer cost (~$20/mo saved), zero VMs, Google's edge blocks unauthenticated traffic before containers even wake, and cryptographic JWT verification protects against header spoofing (defense-in-depth).
- **Local Dev Mode**: Controlled by `AUTH_MODE=dev` **and** `DEBUG=True`. Django enforces a hard startup assertion: if `AUTH_MODE=dev` while `DEBUG=False`, startup raises `ImproperlyConfigured` and aborts. In dev mode, a top banner lets the presenter switch between seeded demo personas (`admin@`, `treasurer@`, `coordinator@`, `viewer@`) via session.
- **Alternatives considered**:
  - *External HTTPS Load Balancer + IAP*: Adds ~$18–25/mo fixed baseline cost and custom domain/SSL cert prerequisite.
  - *App-level `django-allauth` Google OAuth on public Cloud Run*: Exposes unauthenticated traffic directly to Django and Cloud Run billing/cold-starts.

### Decision 3: All-Serverless Private Networking (Direct VPC Egress + Cloud Run Jobs)
- **Choice**: Provision a custom VPC + `/24` subnet + Private Services Access peering (`servicenetworking.googleapis.com`) + Cloud SQL PostgreSQL 16 (`ipv4_enabled = false`, `ssl_mode = "ENCRYPTED_ONLY"`). Attach Cloud Run service and two `google_cloud_run_v2_job` resources (`migrate`, `seed`) via `vpc_access { network_interfaces { ... } egress = "PRIVATE_RANGES_ONLY" }`.
- **Rationale**: Direct VPC Egress avoids the Serverless VPC Access Connector (which provisions hidden `e2-micro` VMs costing ~$15/mo), keeping the architecture genuinely 0-VM. Cloud Run Jobs allow running `manage.py migrate` and `manage.py seed_demo_data` privately without any bastion VM or Cloud SQL public IP.
- **Alternatives considered**:
  - *Cloud SQL Public IP + Cloud SQL Auth Proxy*: Easier initial setup, but leaves a public IPv4 surface on the database instance.
  - *Serverless VPC Access Connector*: Violates the zero-VM constraint and adds fixed monthly VM cost.

### Decision 4: Application-Layer Authenticated IBAN Encryption & Audited Reveal
- **Choice**: Use `cryptography.fernet.MultiFernet` (AES-128-CBC + HMAC-SHA256 authenticated encryption with built-in multi-key rotation via comma-separated `FIELD_ENCRYPTION_KEYS`) wrapped in a custom Django `EncryptedIBANField`. On save, the field normalizes the IBAN (uppercase, strip spaces), validates country length + ISO 13616 MOD-97 checksum, stores `iban_last4` and `iban_country` in separate non-sensitive columns, and encrypts the full IBAN before persisting.
- **Presentation & Reveal**:
  - Model `__str__` and default template helpers **always** return `masked_iban` (e.g., `ES** **** **** **** **** 1234`).
  - Plaintext IBAN is never passed in list/detail page contexts or HTML attributes.
  - Clicking "Reveal IBAN" sends an HTMX `POST /billing/mandates/<id>/reveal/` (CSRF-protected). The view checks `Treasurer`/`Admin` role, decrypts the IBAN, atomically inserts an `AuditLog(action="IBAN_REVEALED", ...)` row, and returns an HTML fragment with `Cache-Control: no-store, private` plus a client-side auto-hide timer (e.g., 30 seconds) or hide button.
- **Alternatives considered**:
  - *Cloud SQL disk encryption alone*: Protects physical disks, but anyone with DB read access, backups, or SQL dumps sees plaintext IBANs.
  - *Envelope encryption with Cloud KMS per row*: Higher security for massive multi-tenant deployments, but adds per-row KMS network latency and local-dev emulation complexity; `MultiFernet` with Secret Manager key rotation provides strong authenticated encryption and identical local/cloud behavior, with a clean upgrade path to Cloud KMS envelope encryption later.

### Decision 5: Relational Data Model & Immutable Audit Trail
- **Core Entities**:
  - `Guardian` (`full_name`, `tax_id_dni`, `email`, `phone`, `address`, `notes`, `is_active`, timestamps)
  - `Student` (`guardian` FK, `full_name`, `birth_date`, `grade`, `allergies_medical_notes`, `is_active`, timestamps)
  - `Activity` (`name`, `category`, `schedule_text`, `instructor_name`, `academic_term`, `monthly_fee_eur` Decimal, `max_capacity`, `is_active`)
  - `Enrollment` (`student` FK, `activity` FK, `status` [`ACTIVE`, `WAITLISTED`, `WITHDRAWN`], `discount_percent` Decimal, `start_date`, `end_date`; unique constraint on active `(student, activity)`)
  - `SepaMandate` (`guardian` OneToOne/FK, `mandate_ref` unique, `account_holder_name`, `iban_encrypted`, `iban_country`, `iban_last4`, `bic`, `signed_date`, `is_active`)
  - `Invoice` (`invoice_number` unique e.g. `INV-2026-10-0001`, `guardian` FK, `billing_year`, `billing_month`, `due_date`, `total_eur` Decimal, `status` [`DRAFT`, `ISSUED`, `PAID`, `OVERDUE`, `CANCELLED`]; unique constraint on `(guardian, billing_year, billing_month)` excluding `CANCELLED`)
  - `InvoiceLine` (`invoice` FK, `enrollment` FK nullable, `description`, `unit_fee_eur`, `discount_percent`, `line_total_eur`)
  - `Payment` (`invoice` FK, `amount_eur`, `method` [`SEPA_DD`, `BANK_TRANSFER`, `CASH`], `reference`, `paid_at`, `recorded_by` FK)
  - `AuditLog` (`created_at`, `actor_email`, `actor_role`, `action`, `target_type`, `target_id`, `metadata_json`, `request_id`, `ip_address`) — model overrides `save()` (reject updates) and `delete()` (raise `PermissionDenied`), and Django Admin marks it strictly read-only (`has_add_permission = False`, `has_change_permission = False`, `has_delete_permission = False`).

### Decision 6: Django Security Hardening & Container Posture
- **Container**: Non-root user (`appuser`), minimal `python:3.12-slim`, read-only static assets compiled at build time, Gunicorn with `2` workers / `4` threads tuned for Cloud Run 1 vCPU / 512 MiB memory.
- **HTTP Security**:
  - `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` (Cloud Run terminates TLS).
  - Production settings enforce `SECURE_SSL_REDIRECT = True` (exempting `/healthz`), `SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`, `SESSION_COOKIE_HTTPONLY = True`, `CSRF_COOKIE_SAMESITE = "Lax"`, `SECURE_HSTS_SECONDS = 31536000`, `X_FRAME_OPTIONS = "DENY"`.
  - Strict Content-Security-Policy middleware (`default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'`).
  - Logging filter scrubbing IBAN patterns (`[A-Z]{2}\d{2}[A-Z0-9]{11,30}`) from application logs.

### Decision 7: Split OpenTofu Stacks (`infra/base` + `infra/runtime`) & GitHub + Google Cloud Build FinOps Lifecycle
- **Choice**: Split OpenTofu into two stacks sharing state over a GCS remote backend (`terraform_remote_state`):
  - `infra/base/`: Always-on foundation costing ~€0.20/month (APIs, VPC/Subnet/PSA, Artifact Registry, Secret Manager secrets, Runtime & Deployer Service Accounts, and Cloud Build triggers).
  - `infra/runtime/`: Ephemeral demo stack containing Cloud SQL PostgreSQL 16 (with a `random_id` name suffix to avoid GCP's 7-day Cloud SQL instance name reservation on recreate), Cloud Run v2 Direct IAP service, and Cloud Run Jobs (`migrate` & `seed`).
  - Host Git code in a free private **GitHub** repo connected to **Google Cloud Build** (2nd-gen connection, 2,500 free build-min/month) with 5 pipelines in `pipelines/`: `cloudbuild-build.yaml`, `cloudbuild-demo-up.yaml`, `cloudbuild-demo-down.yaml`, `cloudbuild-sql-pause.yaml`, and `cloudbuild-sql-resume.yaml`.
- **Rationale**: Cloud SQL is the only resource costing >€5/month (~€9–12/mo running 24/7). Isolating it in `infra/runtime/` lets the operator destroy it in one click (`demo-down` → **~€0.20/mo idle**) and recreate + migrate + seed fresh fake data before any demo (`demo-up` → ~6–8 min, pennies per demo), OR pause/resume compute in ~1–2 min (`sql-pause`/`sql-resume` → **~€1.70/mo** disk-only while preserving demo edits). Using GitHub + Cloud Build avoids deprecated Cloud Source Repositories and ~$1,000/mo Secure Source Manager while keeping 100% of operational triggers, IAM, and audit logs inside the GCP Console.
- **Alternatives considered**:
  - *GCP Secure Source Manager*: Native Git inside GCP, but ~$1,000/month minimum instance pricing blows past the <€5/month goal.
  - *GitHub Actions + Workload Identity Federation*: Strong developer UX, but splits operational controls outside GCP Console and requires extra OIDC/WIF setup.
  - *Single monolithic `infra/` stack*: Cannot destroy Cloud SQL cleanly without also tearing down Artifact Registry, VPC peering, and Secret Manager keys.

## Risks / Trade-offs

- **[Cloud Run cold starts on scale-to-zero]** → Keep container lean (Python slim, vendored HTMX, precompiled Tailwind CSS, no heavy ML/ORM bloat) and set lightweight Gunicorn worker config so cold starts stay ~1–2s, acceptable for very low internal school staff traffic.
- **[Cloud Run Direct IAP requires Google Workspace Org + OAuth Consent Screen]** → Document the exact prerequisite clearly in `infra/README.md` (GCP Organization + Internal OAuth consent screen); keep `var.iap_authorized_members` parameterized so operators can bind their Google Workspace domain or Google Group cleanly.
- **[Cloud SQL PostgreSQL does not scale to zero automatically]** → Solved via the two-stack split (`demo-down` destroys Cloud SQL to ~€0.20/mo total idle; `sql-pause` stops compute to ~€1.70/mo while keeping data) plus a `random_id` instance suffix so repeated `demo-down` → `demo-up` cycles never hit GCP's 7-day instance name reservation lock.
- **[Cloud Build GitHub 2nd-gen connection requires one-time OAuth click in GCP Console]** → Keep `enable_github_triggers = false` by default in `infra/base/variables.tf` so initial `tofu apply` succeeds cleanly before linking GitHub, and ensure every `pipelines/cloudbuild-*.yaml` works identically via `gcloud builds submit` or Console triggers.
- **[`db_password` / `field_encryption_key` generated in OpenTofu state]** → Store both `infra/base` and `infra/runtime` state in an encrypted GCS bucket with restricted IAM (never local state committed to git), keep Secret Manager secrets in `infra/base/` so keys persist across runtime recreations, and allow out-of-band secret rotation via `gcloud secrets versions add`.
- **[Bootstrap first Admin user in GCP]** → Support an `INITIAL_ADMIN_EMAILS` env var (comma-separated Workspace emails) read during IAP user provisioning so the first Workspace admin automatically gets the `Admin` role and `is_staff=True` without needing SSH or manual `createsuperuser`.

## Migration Plan

1. **Local Demo Verification**:
   - Start `docker compose up --build` in `app/`, run migrations + `seed_demo_data`, verify all 4 roles via local persona switcher, test IBAN masking/reveal + audit log, CSV import, and test suite.
2. **One-Time GCP Foundation Bootstrap (`infra/base/`)**:
   - Create GCS state bucket, configure `infra/base/backend.tf` and `infra/base/terraform.tfvars`, and run `tofu init && tofu apply` in `infra/base/`.
   - (Optional one-time click) Connect the GitHub repo in GCP Console → Cloud Build → Repositories (2nd gen), then enable `enable_github_triggers = true` in `infra/base/` to register the 5 Console triggers.
   - Run `build-app` pipeline (or `gcloud builds submit --config pipelines/cloudbuild-build.yaml`) to test, build, and push the initial container image to Artifact Registry.
3. **On-Demand Demo Lifecycle (`pipelines/` + `infra/runtime/`)**:
   - **Before a demo (fresh DB)**: Trigger `demo-up` in Cloud Build Console → runs `tofu apply` on `infra/runtime/` (provisions Private Cloud SQL + Cloud Run Direct IAP + Jobs), executes `migrate` job, executes `seed_demo_data` job, and prints the live IAP URL.
   - **Between close demos (keep edits, ~€1.70/mo)**: Trigger `sql-pause` after demo and `sql-resume` (~1–2 min) before the next demo.
   - **Long idle / post-demo (~€0.20/mo)**: Trigger `demo-down` in Cloud Build Console → destroys `infra/runtime/` ONLY (removes Cloud SQL & Cloud Run while preserving `infra/base/`, Docker image, and secrets).
4. **Legacy Google Sheets Migration**:
   - Export existing Google Sheets tab to UTF-8 CSV matching the CRM import template.
   - Upload via the CRM CSV Import screen (as `Admin`/`Treasurer`), verify dry-run preview, and commit atomically.
5. **Rollback Strategy**:
   - Application rollback: Route 100% traffic back to the previous Cloud Run revision (`gcloud run services update-traffic`).
   - Database rollback: Restore from Cloud SQL automated point-in-time recovery / daily backup before destructive schema changes (or re-run `demo-down` → `demo-up` for synthetic demo resets).
