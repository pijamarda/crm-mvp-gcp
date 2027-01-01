# School Extra-Activities CRM (Serverless GCP MVP)

A properly secured MVP CRM for managing school extra-curricular activities (migrated from Google Sheets), handling family personal data, student enrollments, monthly EUR invoicing, and European SEPA/IBAN bank mandates using **strictly synthetic demo data**.

## Architecture Highlights

- **Single-Container App (`app/`)**: Django 5 + HTMX (vendored locally) + Tailwind CSS (compiled via standalone CLI, zero runtime Node server) + Gunicorn + WhiteNoise.
- **100% Serverless GCP Compute (`infra/`)**: Cloud Run v2 (`min_instance_count = 0`, scale-to-zero), Cloud Run Jobs for database migrations and demo seeding, and Direct VPC Egress (`PRIVATE_RANGES_ONLY`) — **zero Compute Engine VMs and zero Serverless VPC Access Connector VMs**.
- **Google Workspace Zero-Trust Auth**: Cloud Run Direct Identity-Aware Proxy (`iap_enabled = true`, no External Load Balancer cost) + cryptographic verification of `X-Goog-IAP-JWT-Assertion` in Django + internal RBAC (`Admin`, `Treasurer`, `Coordinator`, `Viewer`).
- **Sensitive Bank Data Protection**: ISO 13616 MOD-97 SEPA/IBAN validation, application-layer authenticated encryption (`MultiFernet` with key rotation via GCP Secret Manager), masked-by-default UI rendering (`ES** **** **** **** **** 1234`), role-gated `POST` reveal with `Cache-Control: no-store`, IBAN-redacting logs, and an immutable append-only audit log.
- **Sub-€5/Month FinOps Lifecycle (`infra/base/`, `infra/runtime/`, `pipelines/`)**:
  - `infra/base/` stays always-on (~€0.20/month idle): APIs, VPC/Private Services Access, Artifact Registry, Secret Manager, Service Accounts, Cloud Build triggers.
  - `infra/runtime/` holds Cloud SQL PostgreSQL (Private IP only, `random_id` suffix to prevent GCP's 7-day instance name lock) + Cloud Run service & jobs — spun up before a demo (`demo-up`), paused between close demos (`sql-pause` / `sql-resume`, ~€1.70/month), or destroyed completely (`demo-down`, ~€0.20/month total idle).

## Repository Layout

```text
.
├── openspec/          # OpenSpec spec-driven planning & change artifacts
├── docs/              # Zero-build interactive presentation & operator manual (GitHub Pages)
├── infra/
│   ├── base/          # Always-on OpenTofu foundation (~€0.20/mo idle)
│   ├── runtime/       # Ephemeral on-demand OpenTofu stack (Cloud SQL + Cloud Run)
│   └── README.md      # Full GCP bootstrap, IAP, GitHub/Cloud Build & FinOps runbook
├── pipelines/         # Google Cloud Build YAMLs (build, demo-up, demo-down, sql-pause/resume)
├── app/               # Single-container Django + HTMX + Tailwind CSS application
├── Makefile           # Fast local development & validation shortcuts
└── README.md
```

## Quick Start: Local Development (Fast GUI Iteration)

### Option A: Docker Compose (PostgreSQL 16 + Live Django + Live Tailwind `--watch`)

Edits to HTML templates, Python views, and Tailwind utility classes reload immediately without rebuilding Docker images:

```bash
cp app/.env.example app/.env
make dev
```

`make dev` automatically runs `migrate --noinput` and `seed_demo_data --if-empty` on startup (preserving your local UI edits across restarts; you can still run `make migrate` or `make seed` manually anytime).

Open **http://localhost:8000** — use the **Local Dev Persona Switcher** banner at the top to test all four roles (`Admin`, `Treasurer`, `Coordinator`, `Viewer`) in one click.

### Option B: Native Python (No Docker, SQLite fallback when `DEBUG=True`)

```bash
cd app
uv venv .venv && source .venv/bin/activate
uv pip install -r requirements.txt
cp .env.example .env
# Leave DATABASE_URL / DB_HOST unset in .env to use local SQLite when DEBUG=True
python manage.py migrate
python manage.py seed_demo_data
python manage.py runserver
```

### Demo Staff Personas (Local Dev Only)

| Role | Email | Capabilities |
|---|---|---|
| **Admin** | `admin@colegio-demo.es` | Full CRM, Billing, IBAN Reveal, CSV Import, Audit Log, Django Admin (`/admin/`) |
| **Treasurer** | `tesoreria@colegio-demo.es` | Billing, Monthly Invoicing, Payment Reconciliation, Audited IBAN Reveal, SEPA Export, CSV Import, Audit Log |
| **Coordinator** | `coordinacion@colegio-demo.es` | Manage Families, Students, Activities, Enrollments (no IBAN reveal, no billing mutations, no `/admin/`) |
| **Viewer** | `lectura@colegio-demo.es` | Read-only CRM overview (masked IBANs only, no mutations, no `/admin/`) |

> **Security Safeguard:** The local dev switcher is strictly disabled when `DEBUG=False`. Attempting to start the app with `DEBUG=False` and `AUTH_MODE=dev` fails closed immediately at startup.

## Running Tests

```bash
make test
# Or directly inside app/ venv:
cd app && pytest
```

## Interactive Presentation & GitHub Pages Manual (`docs/`)

Open [docs/index.html](docs/index.html) directly in any browser (or serve via `python3 -m http.server -d docs 8080`) for an interactive walkthrough of the serverless GCP architecture, 4-role RBAC & IBAN reveal lab, FinOps cost calculator, and copyable operator cheat sheets.

To publish on **GitHub Pages**:
1. In your GitHub repo → **Settings → Pages** → set **Source** to **GitHub Actions** *(free on public repos; GitHub Pro/Team required for private repos)*.
2. Push to `main` (or trigger `.github/workflows/pages.yml` manually under **Actions**).

## Deploying to Google Cloud (All-Serverless + FinOps Pipelines)

See [infra/README.md](infra/README.md) for the complete step-by-step runbook covering:
1. Google Workspace Organization & Internal IAP OAuth consent screen prerequisite.
2. One-time GCS remote state + `infra/base/` OpenTofu bootstrap.
3. Connecting GitHub to Google Cloud Build (2nd gen) or running `gcloud builds submit`.
4. Running `build-app`, `demo-up`, `sql-pause`, `sql-resume`, and `demo-down`.
