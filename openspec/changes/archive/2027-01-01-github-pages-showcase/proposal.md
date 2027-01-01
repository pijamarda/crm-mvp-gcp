# Proposal

## Why

While the CRM MVP and all-serverless GCP FinOps pipelines are live and documented in Markdown READMEs, presenting the architecture, security controls (Google Workspace Direct IAP, Private Cloud SQL, MultiFernet IBAN encryption, immutable audit trail), and sub-€5/month Cloud Build lifecycle to technical or non-technical stakeholders is much more compelling through a visual, interactive walkthrough and quick-reference manual hosted on GitHub Pages.

## What Changes

- **Interactive Presentation & Short Operator Manual (`docs/`)**: Self-contained, zero-build static web app (`docs/index.html`, `docs/styles.css`, `docs/app.js`, `docs/.nojekyll`) runnable both on GitHub Pages and offline directly in any local browser.
  - **Interactive Architecture Explorer**: Clickable serverless GCP topology diagram showing security controls, OpenTofu files, and cost for every component.
  - **Interactive Security & Migration Walkthrough (Slide Mode)**: Keyboard-navigable story comparing Legacy Google Sheets vs. Zero-Trust Serverless CRM, with interactive 4-role RBAC simulator (`Admin`, `Treasurer`, `Coordinator`, `Viewer`) and simulated masked-vs-audited IBAN reveal + live audit trail preview.
  - **Interactive FinOps Cost Simulator**: Toggle between Parked (`demo-down`, ~€0.20/mo), SQL Paused (`sql-pause`, ~€1.70/mo), and Live Demo hours/month to visualize monthly GCP cost vs. the €5/month target.
  - **Short Operator Manual**: Tabbed, copy-to-clipboard command guides for Local Fast-Iteration (`make dev`), GCP Bootstrap (`infra/base/`), 1-Click Cloud Build Triggers & Phone Access, and Legacy Google Sheets CSV Import.
- **GitHub Pages Deployment Workflow (`.github/workflows/pages.yml`)**: Official GitHub Actions Pages workflow publishing `docs/` automatically on push to `main` (and via manual `workflow_dispatch`).
- **Operational Runbook Polish (`infra/README.md`, `README.md`)**: Document real-world deployment learnings (creating the IAP service identity prior to first `demo-up`, `--service-account` + `--gcs-source-staging-dir` flags for manual `gcloud builds submit`, mobile browser/Cloud Shell trigger tips, and link to the interactive `docs/` showcase).

### In Scope
- Zero-dependency static site under `docs/` containing strictly synthetic/sanitized examples (never real project secrets, real IBANs, or private credentials).
- `.github/workflows/pages.yml` using official `actions/upload-pages-artifact` + `actions/deploy-pages`.
- Documentation updates in `infra/README.md` and root `README.md`.

### Out of Scope
- Static site generators requiring Node/npm build steps (Hugo/Docusaurus/Nextra) — keeping `docs/` pure HTML/CSS/JS guarantees instant offline opening and zero dependency maintenance.
- Backend API calls from GitHub Pages to live Cloud Run (all interactive simulations run 100% client-side with synthetic data).

## Capabilities

### New Capabilities
- `interactive-docs-showcase`: Self-contained static GitHub Pages interactive presentation and operator manual under `docs/`, with clickable serverless architecture explorer, interactive RBAC/IBAN security simulator, FinOps cost calculator, copyable runbook tabs, and automated GitHub Pages deployment workflow.

### Modified Capabilities
<!-- None — existing CRM and GCP infrastructure behavior is unchanged. -->

## Impact

- **Repository files**: Adds `docs/` (`index.html`, `styles.css`, `app.js`, `.nojekyll`), `.github/workflows/pages.yml`, and updates `infra/README.md` and `README.md`.
- **Security**: Contains zero secrets, zero live endpoints with credentials, and strictly synthetic Spanish/EU demo examples.
