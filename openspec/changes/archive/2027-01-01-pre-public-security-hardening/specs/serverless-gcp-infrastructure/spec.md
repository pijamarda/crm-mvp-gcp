# serverless-gcp-infrastructure Delta Specification

## MODIFIED Requirements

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
