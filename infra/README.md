# Infrastructure & FinOps Runbook (`infra/` + `pipelines/`)

All-serverless Google Cloud Platform deployment defined in **OpenTofu (`>= 1.6`)** with **zero Compute Engine VMs** and **zero Serverless VPC Access Connector VMs**.

## Cost-Optimized Two-Stack Architecture

| State | Active Resources | Estimated Monthly Cost |
|---|---|---|
| **Parked (`demo-down`)** | `infra/base/` only (VPC, Artifact Registry <0.5 GB free tier, 3 Secret Manager secrets, IAM, Cloud Build triggers) | **~€0.20 / month** |
| **Paused (`sql-pause`)** | `infra/base/` + Cloud Run (`min=0`) + Cloud SQL stopped (`activation_policy=NEVER`, 10 GB disk only) | **~€1.70 / month** |
| **Live Demo (`demo-up`)** | `infra/base/` + `infra/runtime/` (Cloud SQL `db-f1-micro` running + Cloud Run Direct IAP) | **~€0.02 / hour** (~€10/mo if left on 24/7) |

---

## Prerequisites

1. **Google Workspace Organization & Internal OAuth Consent Screen**:
   - Direct Identity-Aware Proxy (`iap_enabled = true`) on Cloud Run with Workspace domain/group policies requires a GCP project inside a **Google Workspace Organization**.
   - In GCP Console → **APIs & Services → OAuth consent screen**, configure User Type = **Internal** (one-time per GCP project).
2. **Tools (for one-time local bootstrap)**:
   - `gcloud` CLI authenticated (`gcloud auth login && gcloud auth application-default login`)
   - `tofu` (OpenTofu `>= 1.6`)
3. **GitHub Repository**:
   - Push this repository to GitHub (private or public — zero secrets or real PII are tracked; enable branch protection on `main` if public) to avoid deprecated Cloud Source Repositories and ~$1,000/mo Secure Source Manager.

---

## Step 1: One-Time GCS Remote State Bucket

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="europe-southwest1"
export STATE_BUCKET="${PROJECT_ID}-tofu-state"

gcloud storage buckets create "gs://${STATE_BUCKET}" \
  --project="${PROJECT_ID}" \
  --location="${REGION}" \
  --uniform-bucket-level-access

gcloud storage buckets update "gs://${STATE_BUCKET}" --versioning
```

## Step 2: Bootstrap `infra/base/` (Always-On Foundation)

```bash
cd infra/base
cp backend.tf.example backend.tf
cp terraform.tfvars.example terraform.tfvars
# Edit backend.tf (set bucket) and terraform.tfvars (project_id, workspace domain, admin email, IAP group)

tofu init
tofu validate
tofu plan
tofu apply
```

This provisions APIs, VPC + Direct VPC Egress subnet + Private Services Access, Artifact Registry, persistent Secret Manager secrets (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `FIELD_ENCRYPTION_KEY`), and least-privilege Service Accounts (`school-crm-runtime`, `school-crm-builder`, and `school-crm-deployer`).

### One-Time Google Workspace Groups RBAC Setup (Level 2)

All CRM access and role assignment is managed exclusively through Google Workspace Groups (roles/groups are read-only in Django Admin, with `break_glass_admin_emails` retained for emergency recovery):

1. In **Google Admin Console (`admin.google.com`) → Directory → Groups**, create the 4 role groups matching `google_role_groups` in `infra/base/terraform.tfvars`:
   - `crm-admins@<your-domain>` → **Admin** (full CRM + Django Admin)
   - `crm-treasurers@<your-domain>` → **Treasurer** (billing + SEPA IBAN reveal + audit log)
   - `crm-coordinators@<your-domain>` → **Coordinator** (families, students, activities, enrollments)
   - `crm-viewers@<your-domain>` → **Viewer** (read-only)
2. In **Google Admin Console → Account → Admin roles → Groups Reader → Admins → Assign service accounts**, add:
   ```text
   school-crm-runtime@<YOUR_PROJECT_ID>.iam.gserviceaccount.com
   ```
   *(Keyless ADC — no JSON service account key or Domain-Wide Delegation required; works on Cloud Identity Free and all Google Workspace editions.)*

Ensure the GCP IAP Service Agent exists in your project before the first `demo-up` run:
```bash
gcloud beta services identity create --service=iap.googleapis.com --project="${PROJECT_ID}"
```

## Step 3: Connect GitHub to Google Cloud Build (2nd Gen)

1. Open **GCP Console → Cloud Build → Repositories (2nd gen)** → **Link Repository** and connect your GitHub repo (one-time GitHub App authorization). *(Note: on public GitHub repositories, enable branch protection on `main` and never add unapproved `pull_request` triggers; Cloud Build commit check links include your GCP project number.)*
2. Copy the repository resource path (`projects/<project>/locations/<region>/connections/<conn>/repositories/<repo>`).
3. In `infra/base/terraform.tfvars`, set `enable_github_triggers = true` and `github_repository_resource = "..."`, then run `tofu apply`.

This creates 5 triggers directly inside **GCP Console → Cloud Build → Triggers**:
- `school-crm-build-app` (auto on push to `main`, or manual)
- `school-crm-demo-up` (manual 1-click)
- `school-crm-demo-down` (manual 1-click)
- `school-crm-sql-pause` (manual 1-click)
- `school-crm-sql-resume` (manual 1-click)

*(You can trigger these from any desktop or phone browser by bookmarking `https://console.cloud.google.com/cloud-build/triggers;region=${REGION}?project=${PROJECT_ID}`, or from the **GCP mobile app → Cloud Shell** via `gcloud builds triggers run school-crm-demo-down --region=${REGION} --branch=main`.)*

---

## Step 4: On-Demand Demo FinOps Lifecycle

When running `gcloud builds submit` manually from your terminal instead of clicking a Console trigger, pass `--service-account` and `--gcs-source-staging-dir` so our least-privilege deployer SA reads from the state bucket without needing default Cloud Build bucket access:

```bash
export DEPLOYER_SA="projects/${PROJECT_ID}/serviceAccounts/school-crm-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
export STAGING_DIR="gs://${STATE_BUCKET}/cloudbuild-source"
```

### A. Build & Push Container Image (`build-app`)
Click **Run** on `school-crm-build-app` in Cloud Build Console, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${DEPLOYER_SA}" \
  --gcs-source-staging-dir="${STAGING_DIR}" \
  --config=pipelines/cloudbuild-build.yaml \
  --substitutions="_REGION=${REGION}" .
```

### B. Spin Up Demo + Migrate + Seed Fake Data (`demo-up`, ~6–8 min)
Click **Run** on `school-crm-demo-up`, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${DEPLOYER_SA}" \
  --gcs-source-staging-dir="${STAGING_DIR}" \
  --config=pipelines/cloudbuild-demo-up.yaml \
  --substitutions="_REGION=${REGION},_TF_STATE_BUCKET=${STATE_BUCKET}" .
```
Because `infra/runtime/database.tf` appends a `random_id` suffix to the Cloud SQL instance name, you can run `demo-down` → `demo-up` repeatedly without ever hitting GCP's 7-day Cloud SQL instance name reservation lock.

### C. Pause / Resume Cloud SQL Between Close Demos (~€1.70/mo, keeps edits)
- Pause: Click **Run** on `school-crm-sql-pause` (or run with `--config=pipelines/cloudbuild-sql-pause.yaml`)
- Resume (~1–2 min): Click **Run** on `school-crm-sql-resume` (or run with `--config=pipelines/cloudbuild-sql-resume.yaml`)

### D. Tear Down Demo Stack After Presenting (`demo-down`, ~€0.20/mo idle)
Click **Run** on `school-crm-demo-down`, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --service-account="${DEPLOYER_SA}" \
  --gcs-source-staging-dir="${STAGING_DIR}" \
  --config=pipelines/cloudbuild-demo-down.yaml \
  --substitutions="_REGION=${REGION},_TF_STATE_BUCKET=${STATE_BUCKET}" .
```
Only `infra/runtime/` (Cloud SQL + Cloud Run) is destroyed. Your VPC, Artifact Registry image, and Secret Manager keys in `infra/base/` stay ready for the next `demo-up`.

---

## Rotating the SEPA IBAN Field Encryption Key

`FIELD_ENCRYPTION_KEYS` supports zero-downtime key rotation via `MultiFernet`:
1. Generate a new Fernet key:
   ```bash
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. Add a new Secret Manager version to `school-crm-field-encryption-key` formatted as `<NEW_KEY>,<OLD_KEY>`:
   ```bash
   printf '%s' "<NEW_KEY>,<OLD_KEY>" | gcloud secrets versions add school-crm-field-encryption-key --data-file=-
   ```
3. New or updated IBANs encrypt with `<NEW_KEY>`, while existing rows seamlessly decrypt with `<OLD_KEY>`.
