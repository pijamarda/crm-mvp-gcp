# Proposal

## Why

School extra-curricular activities are currently managed in shared Google Sheets containing sensitive family personal data, student enrollments, monthly payments, invoices, and parent SEPA bank account numbers (IBANs). Spreadsheets lack field-level encryption, granular role-based access control, audit trails for viewing bank details, and reliable relational integrity—creating serious privacy, security, and operational risks.

This change introduces a working, properly secured MVP CRM deployed on all-serverless Google Cloud infrastructure (`infra/`) with a single-container Django + HTMX + Tailwind CSS application (`app/`) pre-loaded with realistic fake Spanish/EU school data for demonstration.

## What Changes

- **All-serverless, Split-Stack GCP Infrastructure (`infra/base/` & `infra/runtime/`)**: OpenTofu configuration separated into an always-on low-cost foundation (`infra/base/`, ~€0.20/mo: APIs, VPC/Private Services Access, Artifact Registry, Secret Manager, Service Accounts, Cloud Build triggers) and an ephemeral on-demand demo stack (`infra/runtime/`: Cloud SQL PostgreSQL Private IP with random suffix, Cloud Run v2 scale-to-zero with Direct IAP, and Cloud Run Jobs for migrations/seeding) with zero VMs and zero VPC Access Connector VMs.
- **Google Cloud Build CI/CD & Demo FinOps Pipelines (`pipelines/`)**: Native GCP Cloud Build pipelines linked to a private GitHub repository for testing/building container images (`build-app`), spinning up Cloud SQL + Cloud Run + migrations + demo data (`demo-up`), tearing down only the >€5/mo runtime/SQL stack (`demo-down`), and optionally pausing/resuming Cloud SQL (`sql-pause` / `sql-resume`).
- **Google Workspace Authentication & RBAC (`app/`)**: Cryptographic verification of Cloud Run Direct IAP JWT assertions (`X-Goog-IAP-JWT-Assertion`), automatic/controlled user mapping to Django roles (`Admin`, `Treasurer`, `Coordinator`, `Viewer`), locked-down Django Admin access, and a strictly local-only development user switcher for offline/local demos.
- **School Extra-Activities CRM (`app/`)**: Relational data model and modern HTMX + Tailwind CSS web interface for Guardians/Families, Students, Extra-Activities, Enrollments, SEPA Direct Debit Mandates, Monthly Invoices, and Payments, plus Django Admin and an idempotent fake-data seeder (alongside a legacy CSV import workflow representing the Google Sheets migration).
- **Sensitive Bank & PII Protection (`app/`)**: Application-layer authenticated encryption for IBANs (stored encrypted in PostgreSQL using keys from Secret Manager), masked IBAN presentation by default (`ES** **** **** **** 1234`), role-gated HTMX reveal action, and an immutable audit log recording every IBAN reveal, sensitive export, and financial mutation.

### In Scope (MVP)
- Working local demo via Docker Compose (`app` + PostgreSQL) with fake data and local dev Workspace role switcher.
- Complete, validated two-stack OpenTofu infrastructure (`infra/base/` + `infra/runtime/`) for all-serverless GCP deployment keeping idle cost under €5/month (~€0.20/month when runtime is destroyed, ~€1.70/month when Cloud SQL is paused).
- Google Cloud Build pipelines (`pipelines/`) for container builds (`build-app`), full ephemeral demo spin-up/teardown (`demo-up` / `demo-down`), and fast SQL pause/resume (`sql-pause` / `sql-resume`), triggerable from the GCP Console via GitHub 2nd-gen connection or `gcloud builds submit`.
- Core CRM views (Dashboard, Families/Guardians, Students, Activities & Enrollments, Invoices & Payments, Audit Log) plus Django Admin.
- SEPA/IBAN (EUR) validation, field-level encryption, masked display, authorized reveal with audit trail, and SEPA CSV/payment summary export (non-bank-connected).
- Basic CSV import from a sample legacy Google Sheets export template.

### Out of Scope (MVP)
- Live bank/SEPA XML (pain.008) submission to banking networks or live payment gateway integrations (Stripe/RedSys).
- Automated outbound email/SMS notifications to parents (e.g., SMTP/SendGrid invoice emailing).
- Parent-facing self-service portal (MVP is staff-only via Google Workspace).
- Multi-school / multi-tenant isolation.
- GCP Secure Source Manager (enterprise ~$1,000/mo Git hosting; GitHub free private repo + Google Cloud Build is used instead).

## Capabilities

### New Capabilities
- `workspace-iap-auth`: Google Workspace edge authentication via Cloud Run Direct IAP, cryptographic JWT verification in Django, internal role-based access control, and a strictly local-only dev auth switcher.
- `crm-enrollment-management`: School extra-activities domain models (guardians, students, activities, enrollments), HTMX + Tailwind staff UI, Django Admin, legacy CSV migration import, and synthetic demo data seeding.
- `sepa-billing-and-data-protection`: SEPA/IBAN (EUR) mandate storage with application-layer authenticated encryption, masked-by-default display with audited reveal, monthly invoice generation, payment reconciliation, and immutable audit logging.
- `serverless-gcp-infrastructure`: All-serverless two-stack Google Cloud Platform infrastructure in OpenTofu (`infra/base/` + `infra/runtime/`) and Google Cloud Build pipelines (`pipelines/`) for container builds and sub-€5/month on-demand Cloud SQL / demo lifecycle management.

### Modified Capabilities
<!-- None — greenfield project with no existing capabilities. -->

## Impact

- **Repository structure**: Introduces `infra/base/`, `infra/runtime/` (OpenTofu stacks), `pipelines/` (Google Cloud Build YAMLs), and `app/` (single-container Django + HTMX + Tailwind application, Dockerfile, local `docker-compose.yml`).
- **External services & GCP APIs**: Requires a GitHub repository (linked to Cloud Build 2nd gen) and a Google Cloud project (within a Google Workspace Organization for Internal IAP), enabling Cloud Build, Cloud Run, Cloud SQL Admin, Secret Manager, Artifact Registry, Compute/Service Networking, IAM, and IAP APIs.
- **Dependencies**: Python 3.12, Django 5.x, PostgreSQL (`psycopg`), `google-auth` / `cryptography` (IAP JWT verification & field-level encryption), Gunicorn, WhiteNoise, HTMX, and Tailwind CSS standalone CLI (bundled into container build, zero runtime Node server).
