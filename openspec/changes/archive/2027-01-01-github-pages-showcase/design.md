# Design

## Context

See `proposal.md` for motivation and `specs/interactive-docs-showcase/spec.md` for behavioral requirements. The repository already has an archived `school-crm-mvp` implementation (`app/`, `infra/base/`, `infra/runtime/`, `pipelines/`). This change adds a presentation-ready static site in `docs/` plus `.github/workflows/pages.yml` and small runbook updates in `infra/README.md` and `README.md`.

## Goals / Non-Goals

**Goals:**
- Provide a crisp, high-craft interactive presentation & operator manual that works both hosted on GitHub Pages and opened directly offline from `docs/index.html`.
- Require zero runtime dependencies, zero CDN scripts, and zero build tooling (pure semantic HTML5, modern CSS, and vanilla ES6 JS).
- Support both **Presentation Mode** (step-by-step slide deck navigation with arrow keys / next-prev buttons) and **Free-Scroll Manual Mode** so presenters and engineers can jump directly to any section.

**Non-Goals:**
- Connecting GitHub Pages directly to live GCP APIs or Cloud Run endpoints.
- Introducing a static site generator (`npm`, Hugo, Jekyll plugins).

## Decisions

### Decision 1: Pure Static HTML + CSS + Vanilla JS under `docs/` with `.nojekyll`
- **Choice**: Author `docs/index.html`, `docs/styles.css`, `docs/app.js`, and `docs/.nojekyll`.
- **Rationale**: Zero supply-chain dependencies, instant loading, works identically on GitHub Pages and `file://` offline, and `.nojekyll` ensures GitHub Pages serves files verbatim without Jekyll processing.

### Decision 2: Dual Experience — Guided Presentation Deck + Interactive Sandbox + Operator Manual
- **Choice**: Structure `docs/index.html` into 5 clean navigable sections with an optional top slide stepper (and `←` / `→` keyboard shortcuts):
  1. **Overview & Migration Story**: "Before (Google Sheets)" vs. "After (Zero-Trust Serverless CRM)" visual comparison cards.
  2. **Interactive Serverless Architecture**: Clean inline SVG topology with clickable nodes (`GitHub`, `Cloud Build`, `Direct IAP`, `Cloud Run v2`, `Direct VPC Egress`, `Private Cloud SQL`, `Cloud Run Jobs`, `Secret Manager`, `Artifact Registry`) updating a live inspector card.
  3. **Interactive Security & RBAC Lab**: Live 4-role selector (`Admin`, `Treasurer`, `Coordinator`, `Viewer`), permission matrix, and interactive synthetic SEPA IBAN (`ES15 9999 0000 0000 0000 1001`) mask/reveal widget writing live entries into an interactive append-only audit log preview.
  4. **Interactive FinOps Cost Simulator**: Mode toggle (`demo-down` Parked / `sql-pause` Paused / `Always-On`) + live demo hours/month slider calculating itemized EUR costs and visual progress bar vs. €5/month target.
  5. **Operator Manual (Tabbed Cheat Sheets)**: Local Dev (`make dev`), GCP Bootstrap (`infra/base`), 1-Click Cloud Build Triggers (Desktop & Phone Browser / Cloud Shell), and Legacy Google Sheets CSV Migration—each command block equipped with a one-click Copy button.

### Decision 3: Official GitHub Actions Pages Workflow
- **Choice**: Add `.github/workflows/pages.yml` using `actions/checkout@v4`, `actions/configure-pages@v5`, `actions/upload-pages-artifact@v3` (`path: docs`), and `actions/deploy-pages@v4` with least-privilege permissions (`contents: read`, `pages: write`, `id-token: write`).
- **Rationale**: Official GitHub recommended deployment method; triggers automatically on pushes touching `docs/` or manually via `workflow_dispatch`.

## Risks / Trade-offs

- **[GitHub Pages on private repos requires GitHub Pro/Team]** → Document clearly in `README.md` and `docs/` that GitHub Pages is free once the repo is public (safe because it holds zero secrets and strictly synthetic data), and `docs/index.html` also opens offline in any browser while the repo remains private.
- **[Keeping docs synced with infra/app changes]** → Reference actual repo paths (`infra/base/`, `infra/runtime/`, `pipelines/`, `app/`) and verify no secrets or real project PII appear in `docs/`.
