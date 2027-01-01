# Design

## Context

Making the GitHub repository public (to serve `docs/` via GitHub Pages for free) exposes all source code, test fixtures, Dockerfiles, GitHub Actions workflows, and OpenTofu templates to public scrutiny. Every public-repo risk and defense-in-depth finding from the pre-public security audit must be closed without adding VMs or increasing the sub-€5/month GCP footprint.

## Goals / Non-Goals

**Goals:**
- Guarantee plaintext IBANs never persist anywhere in PostgreSQL—including temporary `django_session` rows during two-step CSV import previews.
- Prevent spreadsheet formula execution, header injection, and malformed-header `500 DataError` audit crashes.
- Eliminate excess IAM privileges on automatic Cloud Build triggers and GitHub Actions workflows on a public repository.
- Ensure local Docker builds and production startups fail closed against accidental secret inclusion or sample key reuse.

**Non-Goals:**
- Introducing external Redis/session infrastructure or third-party secret scanners requiring paid SaaS subscriptions.

## Decisions

### Decision 1: MultiFernet-Encrypted Pending CSV Session Token with 15-Minute TTL
- **Choice**: Encrypt validated `csv_text` via `settings.FIELD_ENCRYPTION_MULTI_FERNET.encrypt(...)` before storing under `request.session["pending_csv_import_enc"]`, and decrypt with `ttl=900` on commit while capping uploads at 2 MB and 2,000 rows.
- **Rationale**: Reuses existing authenticated `MultiFernet` keys from Secret Manager with built-in timestamp verification—requiring zero extra database tables or external caches while keeping `django_session` completely free of plaintext IBANs.

### Decision 2: Right-to-Left Validated `X-Forwarded-For` Parsing & Bounded Audit Fields
- **Choice**: Parse `X-Forwarded-For` from right to left using `ipaddress.ip_address()` (preferring the rightmost valid public IP, falling back to `None` on invalid syntax), validate `X-Cloud-Trace-Context` against `^[A-Za-z0-9_-]{1,64}$`, and widen `AuditLog.target_id` to `CharField(max_length=255)` with explicit slicing.
- **Rationale**: Prevents clients from spoofing audit IPs by prepending values to `X-Forwarded-For` and eliminates PostgreSQL `inet` / `varchar(64)` `DataError` crashes on malformed headers or >64-character URLs.

### Decision 3: Split `school-crm-builder` vs. `school-crm-deployer` Cloud Build Service Accounts
- **Choice**: Provision a dedicated `school-crm-builder` SA granted only `roles/artifactregistry.writer` and `roles/logging.logWriter` for the automatic `build-app` push trigger, and replace `school-crm-deployer`'s project-wide `roles/secretmanager.secretAccessor` with a single secret-level binding on `db_password`.
- **Rationale**: Automatic CI test/build runs on pushes to `main` have zero access to Secret Manager (`FIELD_ENCRYPTION_KEYS`, `DJANGO_SECRET_KEY`, `DB_PASSWORD`), zero access to the GCS OpenTofu state bucket, and zero Cloud Run/SQL admin permissions.

### Decision 4: Two-Job GitHub Pages Workflow & Static Meta CSP
- **Choice**: Split `.github/workflows/pages.yml` into a read-only `build` job (`permissions: contents: read`, `persist-credentials: false`) and a checkout-free `deploy` job (`pages: write`, `id-token: write`), and embed a strict `<meta http-equiv="Content-Security-Policy">` in `docs/index.html`.
- **Rationale**: Follows GitHub's least-privilege Pages deployment model for public repositories and hardens the static showcase against injection.

## Risks / Trade-offs

- **[Existing `infra/base` deployments need `tofu apply` to create `school-crm-builder`]** → Documented in `infra/README.md`; existing runtime services are unaffected during transition.
- **[15-minute CSV preview expiry]** → If an operator waits >15 minutes between preview and commit, the UI prompts them cleanly to re-upload the CSV rather than silently failing.
