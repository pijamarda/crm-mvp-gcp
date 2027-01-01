# interactive-docs-showcase Specification

## Purpose

Delivers a zero-dependency static GitHub Pages interactive presentation and concise operator manual under `docs/` that visually explains the serverless GCP architecture, Google Workspace IAP and IBAN encryption controls, sub-5 EUR FinOps lifecycle, and day-to-day operational runbooks.

## Requirements

### Requirement: Zero-build static site compatible with GitHub Pages and offline viewing
The repository SHALL provide a static web application under `docs/` (`index.html`, `styles.css`, `app.js`, `.nojekyll`) that requires no external JavaScript frameworks or build step, enforces a strict meta `Content-Security-Policy` (`default-src 'none'; script-src 'self'`), supports persistent Light/Dark theme switching (defaulting to system preference), loads cleanly via GitHub Pages as well as directly from a local browser, and contains zero real credentials or real personal data.

#### Scenario: Static site loads cleanly with all relative assets
- **WHEN** a viewer opens `docs/index.html` via GitHub Pages or a local static HTTP server
- **THEN** all stylesheets, scripts, and interactive controls render with zero broken relative asset links and zero secret material present

#### Scenario: Theme toggle switches cleanly between Light and Dark modes
- **WHEN** a viewer clicks the header theme toggle button
- **THEN** the entire page (including cards, code blocks, and the SVG architecture diagram) switches between light and dark palettes and persists the preference in local storage

#### Scenario: Static showcase enforces a strict Content-Security-Policy
- **WHEN** `docs/index.html` is loaded in a browser
- **THEN** the document head includes a `Content-Security-Policy` meta policy restricting scripts to `'self'` and disabling forms and base-URI overrides

### Requirement: Interactive serverless architecture explorer
The presentation SHALL display a clickable architecture diagram with recognizable Google Cloud service icons covering GitHub, Google Cloud Build, Cloud Run Direct IAP, Cloud Run v2, Direct VPC Egress, Private Cloud SQL PostgreSQL, Cloud Run Jobs, Artifact Registry, Cloud IAM, and Secret Manager, updating an inspector panel with security controls, repository file paths, and idle cost when any component is selected.

#### Scenario: Clicking an architecture node updates the detail inspector
- **WHEN** a presenter clicks the Private Cloud SQL or Cloud Run Direct IAP component node in the architecture explorer
- **THEN** the inspector panel updates immediately to display that component's role, security guarantees, OpenTofu file reference, and estimated monthly cost

### Requirement: Interactive security walkthrough with RBAC and IBAN reveal simulator
The presentation SHALL include a keyboard-navigable walkthrough comparing legacy Google Sheets against the zero-trust CRM, an interactive 4-role RBAC switcher (`Admin`, `Treasurer`, `Coordinator`, `Viewer`), and an interactive masked-vs-audited IBAN reveal simulation that appends synthetic audit events live when authorized roles reveal an IBAN and displays a 403 denial when unauthorized roles attempt it.

#### Scenario: Switching roles updates permissions and IBAN reveal behavior
- **WHEN** a presenter selects the `Treasurer` role and clicks "Reveal IBAN (Audited)" in the security simulator
- **THEN** the UI unmasks the synthetic IBAN and appends a timestamped `IBAN_REVEALED` entry to the simulated audit log

#### Scenario: Unauthorized role reveal attempt is denied and logged
- **WHEN** a presenter selects the `Coordinator` or `Viewer` role and clicks "Reveal IBAN (Audited)" in the security simulator
- **THEN** the simulator blocks access with an HTTP 403 message and appends an `UNAUTHORIZED_ACCESS_ATTEMPT` entry to the simulated audit log

### Requirement: Interactive FinOps monthly cost simulator
The presentation SHALL provide an interactive FinOps simulator allowing viewers to switch between Parked (`demo-down`), SQL Paused (`sql-pause`), and Always-On modes alongside a slider for live demo hours per month, dynamically computing itemized and total monthly EUR estimates and indicating whether the configuration stays under the 5 EUR/month budget.

#### Scenario: Adjusting FinOps mode recalculates estimated monthly EUR cost
- **WHEN** a presenter switches from Always-On (~10+ EUR/mo) to Parked (`demo-down`) with 6 live demo hours per month
- **THEN** the simulator dynamically recalculates the total monthly estimate below 1 EUR/month and marks the sub-5 EUR target as met

### Requirement: Concise operator manual with copyable commands and GitHub Pages workflow
The site SHALL include a tabbed operator manual with copy buttons for Local Dev, GCP Bootstrap, 1-Click Cloud Build Triggers, and Legacy CSV Migration, paired with `SECURITY.md`, runbooks in `infra/README.md` and `README.md`, and `.github/workflows/pages.yml` separating a read-only `build` job from a write-scoped `deploy` job.

#### Scenario: GitHub Pages workflow deploys docs directory cleanly
- **WHEN** changes to `docs/` are pushed to `main` or `workflow_dispatch` is triggered
- **THEN** `.github/workflows/pages.yml` builds and uploads the `docs/` artifact with `contents: read` only (`persist-credentials: false`) and deploys it in a separate `deploy` job scoped to `pages: write` and `id-token: write`
