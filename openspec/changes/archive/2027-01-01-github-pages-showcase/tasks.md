# Tasks

## 1. Interactive GitHub Pages Presentation & Manual (`docs/`)

- [x] 1.1 Create `docs/.nojekyll`, `docs/styles.css`, `docs/index.html`, and `docs/app.js` implementing the responsive dual-mode presentation + operator manual (Before/After migration story, clickable SVG serverless architecture explorer, interactive 4-role RBAC & masked/audited IBAN reveal simulator, interactive sub-5 EUR FinOps cost calculator, keyboard slide navigation, and tabbed copy-to-clipboard operator cheat sheets); verify all referenced assets exist, HTML/JS syntax is valid, and zero secrets or real personal data appear in `docs/`.

## 2. GitHub Pages Workflow & Runbook Polish

- [x] 2.1 Create `.github/workflows/pages.yml` deploying `docs/` to GitHub Pages with least-privilege permissions (`contents: read`, `pages: write`, `id-token: write`) on pushes to `main` touching `docs/` and on `workflow_dispatch`; verify YAML parses cleanly.
- [x] 2.2 Update `infra/README.md` and root `README.md` with live-deployment operational learnings (creating the IAP service identity prior to first `demo-up`, `--service-account` + `--gcs-source-staging-dir` flags for manual `gcloud builds submit`, phone browser / mobile Cloud Shell trigger tips, and instructions for viewing/publishing `docs/` on GitHub Pages); verify all documented file paths and commands match the repository.

## 3. End-to-End Verification

- [x] 3.1 Verify `docs/` via a local HTTP check and static asset/JS syntax check, run `make test` to ensure existing Django tests remain 100% green, and validate `openspec validate github-pages-showcase --strict`.

## Workflow follow-up

- Archive `github-pages-showcase` via `/opsx-archive` once reviewed.
