# interactive-docs-showcase Delta Specification

## MODIFIED Requirements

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

### Requirement: Concise operator manual with copyable commands and GitHub Pages workflow
The site SHALL include a tabbed operator manual with copy buttons for Local Dev, GCP Bootstrap, 1-Click Cloud Build Triggers, and Legacy CSV Migration, paired with `SECURITY.md`, runbooks in `infra/README.md` and `README.md`, and `.github/workflows/pages.yml` separating a read-only `build` job from a write-scoped `deploy` job.

#### Scenario: GitHub Pages workflow deploys docs directory cleanly
- **WHEN** changes to `docs/` are pushed to `main` or `workflow_dispatch` is triggered
- **THEN** `.github/workflows/pages.yml` builds and uploads the `docs/` artifact with `contents: read` only (`persist-credentials: false`) and deploys it in a separate `deploy` job scoped to `pages: write` and `id-token: write`
