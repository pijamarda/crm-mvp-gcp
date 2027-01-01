# Tasks

## 1. Identifiers, Session Encryption & CSV/Audit Hardening (`app/`)

- [x] 1.1 Replace real GCP project number and Workspace domain identifiers in `app/accounts/tests.py` with synthetic test placeholders (`123456789012` and `school.org`).
- [x] 1.2 Encrypt pending CSV import preview payloads in `django_session` using `MultiFernet` (15-minute TTL) and enforce 2 MB / 2,000-row upload limits in `app/crm/forms.py`, `app/crm/csv_import.py`, `app/crm/views.py`, and `app/templates/crm/csv_import.html`.
- [x] 1.3 Neutralize spreadsheet formula prefixes and lock `Content-Disposition` filenames in `app/billing/services.py` and `app/billing/views.py`, and harden `AuditLog` IP/header/path validation in `app/audit/models.py`, `app/audit/migrations/0002_alter_auditlog_target_id.py`, `app/audit/services.py`, and `app/config/security.py`.
- [x] 1.4 Reject the `.env.example` sample Fernet key when `DEBUG=False`, enable `CSRF_COOKIE_HTTPONLY`, isolate auth HTTP sessions across threads, pin `app/requirements.txt`, update `app/Dockerfile`, and add `app/.dockerignore`.

## 2. Cloud Build IAM, GitHub Pages Workflow & Security Policy (`infra/`, `docs/`, `.github/`)

- [x] 2.1 Separate `school-crm-builder` (build-only) from `school-crm-deployer` (scoped strictly to `db_password` secret) in `infra/base/iam.tf`, `infra/base/cloud_build.tf`, and `infra/base/outputs.tf`, and narrow Cloud Run `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` in `infra/runtime/cloud_run.tf`.
- [x] 2.2 Split `build` (`contents: read`, `persist-credentials: false`) and `deploy` (`pages: write`, `id-token: write`) jobs in `.github/workflows/pages.yml`, add a strict `Content-Security-Policy` meta tag to `docs/index.html`, update `infra/README.md` and `docs/app.js`, and add `SECURITY.md`.

## 3. Verification

- [x] 3.1 Add security regression tests across `app/accounts/tests.py`, `app/crm/tests.py`, `app/billing/tests.py`, and `app/audit/tests.py`, and verify `make test`, `manage.py check`, `makemigrations --check`, `tofu validate`, and `openspec validate --strict` pass.
