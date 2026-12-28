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
3. **Private GitHub Repository**:
   - Push this repository to a free private GitHub repo (avoids deprecated Cloud Source Repositories and ~$1,000/mo Secure Source Manager).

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

This provisions APIs, VPC + Direct VPC Egress subnet + Private Services Access, Artifact Registry, persistent Secret Manager secrets (`DJANGO_SECRET_KEY`, `DB_PASSWORD`, `FIELD_ENCRYPTION_KEY`), and least-privilege Service Accounts (`school-crm-runtime` and `school-crm-deployer`).

## Step 3: Connect GitHub to Google Cloud Build (2nd Gen)

1. Open **GCP Console → Cloud Build → Repositories (2nd gen)** → **Link Repository** and connect your private GitHub repo (one-time GitHub App authorization).
2. Copy the repository resource path (`projects/<project>/locations/<region>/connections/<conn>/repositories/<repo>`).
3. In `infra/base/terraform.tfvars`, set `enable_github_triggers = true` and `github_repository_resource = "..."`, then run `tofu apply`.

This creates 5 triggers directly inside **GCP Console → Cloud Build → Triggers**:
- `school-crm-build-app` (auto on push to `main`, or manual)
- `school-crm-demo-up` (manual 1-click)
- `school-crm-demo-down` (manual 1-click)
- `school-crm-sql-pause` (manual 1-click)
- `school-crm-sql-resume` (manual 1-click)

*(You can also run any pipeline directly from your terminal without linking GitHub using `gcloud builds submit` below.)*

---

## Step 4: On-Demand Demo FinOps Lifecycle

### A. Build & Push Container Image (`build-app`)
Click **Run** on `school-crm-build-app` in Cloud Build Console, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config=pipelines/cloudbuild-build.yaml \
  --substitutions="_REGION=${REGION}"
```

### B. Spin Up Demo + Migrate + Seed Fake Data (`demo-up`, ~6–8 min)
Click **Run** on `school-crm-demo-up`, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config=pipelines/cloudbuild-demo-up.yaml \
  --substitutions="_REGION=${REGION},_TF_STATE_BUCKET=${STATE_BUCKET}"
```
Because `infra/runtime/database.tf` appends a `random_id` suffix to the Cloud SQL instance name, you can run `demo-down` → `demo-up` repeatedly without ever hitting GCP's 7-day Cloud SQL instance name reservation lock.

### C. Pause / Resume Cloud SQL Between Close Demos (~€1.70/mo, keeps edits)
- Pause: Click **Run** on `school-crm-sql-pause` (or `gcloud builds submit --config=pipelines/cloudbuild-sql-pause.yaml`)
- Resume (~1–2 min): Click **Run** on `school-crm-sql-resume` (or `gcloud builds submit --config=pipelines/cloudbuild-sql-resume.yaml`)

### D. Tear Down Demo Stack After Presenting (`demo-down`, ~€0.20/mo idle)
Click **Run** on `school-crm-demo-down`, or run:
```bash
gcloud builds submit \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --config=pipelines/cloudbuild-demo-down.yaml \
  --substitutions="_REGION=${REGION},_TF_STATE_BUCKET=${STATE_BUCKET}"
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
