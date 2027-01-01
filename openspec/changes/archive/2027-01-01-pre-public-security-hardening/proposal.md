# Proposal

## Why

Before switching the repository visibility on GitHub from private to public to serve the interactive `docs/` presentation on GitHub Pages, a full security audit identified defense-in-depth gaps across CSV preview session storage, SEPA CSV export formula/header sanitization, audit log header/path resilience, production sample-key rejection, Docker build context isolation, Cloud Build CI service account privilege separation, and GitHub Pages CSP/workflow permissions. Recording these controls in OpenSpec ensures future changes preserve every pre-public security invariant.

## What Changes

- **Encrypted CSV Preview Session Payloads & Upload Caps (`app/crm/`)**: Encrypt pending CSV preview data in `django_session` with `MultiFernet` (15-minute TTL) so plaintext IBANs never persist in PostgreSQL session rows, and enforce a 2 MB / 2,000-row upload cap.
- **SEPA CSV Formula & Header Injection Protection (`app/billing/`)**: Neutralize leading spreadsheet formula characters (`=`, `+`, `-`, `@`, `\t`, `\r`) in exported SEPA remittance CSV text cells and restrict `Content-Disposition` filenames to validated `YYYY-MM` periods.
- **Audit Log Header & Path Resilience (`app/audit/`, `app/config/security.py`)**: Parse `X-Forwarded-For` right-to-left using `ipaddress` validation (preventing client IP spoofing and PostgreSQL `inet` `DataError` crashes), bound `X-Cloud-Trace-Context` correlation IDs, and widen/truncate `AuditLog.target_id` to 255 characters.
- **Production Key Guard, Thread-Safe Auth & Docker Isolation (`app/config/`, `app/accounts/`, `app/.dockerignore`)**: Reject the publicly documented `.env.example` sample Fernet key when `DEBUG=False`, enable `CSRF_COOKIE_HTTPONLY`, isolate auth HTTP sessions across Gunicorn threads, pin `requirements.txt`, narrow Cloud Run `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`, and add `app/.dockerignore`.
- **Cloud Build Builder/Deployer SA Separation & Public Repo Hardening (`infra/base/`, `.github/workflows/pages.yml`, `docs/`, `SECURITY.md`)**: Run automatic `build-app` triggers under a dedicated `school-crm-builder` SA with zero Secret Manager or state bucket access, scope `school-crm-deployer` secret access strictly to `db_password`, split `build` and `deploy` job permissions in `pages.yml`, add a `<meta http-equiv="Content-Security-Policy">` to `docs/index.html`, sanitize test fixtures to synthetic identifiers, and add `SECURITY.md`.

### In Scope
- Application, OpenTofu IAM/Cloud Run, Dockerfile/Dockerignore, GitHub Pages workflow/CSP, and test-fixture hardening required for safe public repository visibility.

### Out of Scope
- External WAF / Load Balancer additions (Cloud Run Direct IAP remains the zero-VM edge perimeter) or changes to CRM domain workflows.

## Capabilities

### New Capabilities
<!-- None — hardens existing capabilities. -->

### Modified Capabilities
- `crm-enrollment-management`: Encrypt pending CSV import preview payloads in session storage and enforce 2 MB / 2,000-row upload limits.
- `sepa-billing-and-data-protection`: Reject known sample development Fernet keys when `DEBUG=False`, neutralize spreadsheet formula and header injection in SEPA CSV exports, and harden `AuditLog` against malformed/spoofed headers and long paths.
- `serverless-gcp-infrastructure`: Separate a minimal `school-crm-builder` service account for automatic `build-app` triggers, scope `school-crm-deployer` secret access strictly to `db_password`, and narrow Cloud Run host/CSRF origin configuration.
- `interactive-docs-showcase`: Enforce a strict meta Content-Security-Policy on `docs/index.html`, separate read-only `build` and write-scoped `deploy` jobs in `.github/workflows/pages.yml`, and include `SECURITY.md`.

## Impact

- **Application (`app/`)**: `config/settings.py`, `config/security.py`, `accounts/middleware.py`, `accounts/google_groups.py`, `accounts/tests.py`, `crm/forms.py`, `crm/csv_import.py`, `crm/views.py`, `crm/tests.py`, `billing/services.py`, `billing/views.py`, `billing/tests.py`, `audit/models.py`, `audit/migrations/0002_alter_auditlog_target_id.py`, `audit/services.py`, `audit/tests.py`, `Dockerfile`, `.dockerignore`, `requirements.txt`.
- **Infrastructure & Docs (`infra/`, `docs/`, `.github/`)**: `infra/base/iam.tf`, `infra/base/cloud_build.tf`, `infra/base/outputs.tf`, `infra/runtime/cloud_run.tf`, `infra/README.md`, `docs/index.html`, `docs/app.js`, `.github/workflows/pages.yml`, `SECURITY.md`.
