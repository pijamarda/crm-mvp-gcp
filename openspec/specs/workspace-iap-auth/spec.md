# workspace-iap-auth Specification

## Purpose

Authenticates staff through Google Workspace via Cloud Run Direct Identity-Aware Proxy (IAP), verifies signed identity assertions inside the application, enforces role-based access control, and provides a strictly local-only development switcher for demonstrations.

## Requirements

### Requirement: Cryptographic IAP JWT verification in production
In production mode, the application SHALL authenticate every non-health-check HTTP request exclusively by verifying the cryptographic signature, issuer (`https://cloud.google.com/iap`), expiration, and expected Cloud Run audience (`/projects/<project_number>/locations/<region>/services/<service_name>`) of the `X-Goog-IAP-JWT-Assertion` header using Google's published IAP public keys.

#### Scenario: Valid IAP JWT grants authenticated access
- **WHEN** a request arrives with a valid, unexpired `X-Goog-IAP-JWT-Assertion` header signed by Google IAP for the configured audience and containing an authorized Google Workspace email
- **THEN** the application authenticates the request as the matching staff user and processes the requested view

#### Scenario: Missing or spoofed header is rejected
- **WHEN** a request arrives in production mode without `X-Goog-IAP-JWT-Assertion` or with only an unsigned `X-Goog-Authenticated-User-Email` header
- **THEN** the application MUST reject the request with HTTP 401 Unauthorized and MUST NOT trust the unsigned header

#### Scenario: Tampered, expired, or wrong-audience JWT is rejected
- **WHEN** a request arrives with an invalid signature, an expired `exp` claim, a non-IAP issuer, or an `aud` claim not matching the configured Cloud Run service
- **THEN** the application MUST reject the request with HTTP 403 Forbidden

### Requirement: Google Workspace domain enforcement
The application MUST verify that the email claim extracted from the verified IAP JWT belongs to the configured allowed Google Workspace domain before granting access.

#### Scenario: Email outside allowed Workspace domain is denied
- **WHEN** a verified JWT contains an email address whose domain does not match the configured Google Workspace domain
- **THEN** the application MUST reject the request with HTTP 403 Forbidden

#### Scenario: Email within allowed Workspace domain is accepted
- **WHEN** a verified JWT contains an email address belonging to the configured Google Workspace domain and the user is active
- **THEN** the application permits access according to the user's assigned role

### Requirement: Role-based access control for CRM staff
The application SHALL enforce four distinct staff roles—`Admin`, `Treasurer`, `Coordinator`, and `Viewer`—where least-privilege defaults apply to newly provisioned users and only `Admin` users can access the administrative panel.

#### Scenario: Newly authenticated Workspace user receives minimal access
- **WHEN** an authorized Google Workspace user logs in for the first time without a pre-assigned role
- **THEN** the application provisions the user account with the read-only `Viewer` role and `is_staff = False`

#### Scenario: Coordinator attempts to view sensitive bank or admin views
- **WHEN** a user with the `Coordinator` role requests an unmasked IBAN reveal or attempts to open the administrative panel
- **THEN** the application MUST return HTTP 403 Forbidden

#### Scenario: Treasurer accesses billing and IBAN workflows without admin access
- **WHEN** a user with the `Treasurer` role accesses invoice management, payment reconciliation, and IBAN reveal actions
- **THEN** the application allows those operations while denying access to the administrative panel with HTTP 403 Forbidden

#### Scenario: Admin accesses full CRM and administrative panel
- **WHEN** a user with the `Admin` role accesses any CRM view, billing view, audit log, or the administrative panel
- **THEN** the application grants access to all views and administrative actions

### Requirement: Unauthenticated liveness health endpoint
The application SHALL expose a dedicated `/healthz` endpoint that returns HTTP 200 OK without requiring IAP headers and without exposing sensitive application or database details.

#### Scenario: Platform health probe succeeds without IAP assertion
- **WHEN** an unauthenticated HTTP GET request is sent to `/healthz`
- **THEN** the application returns HTTP 200 OK with a minimal status payload containing no personal data, secrets, or stack traces

### Requirement: Strictly local-only development auth switcher
The application SHALL support a mock Google Workspace user switcher only when both development mode and explicit local auth mode are enabled, and MUST refuse to start if local auth mode is enabled while debug mode is disabled.

#### Scenario: Switching demo personas in local development
- **WHEN** the application runs locally with debug mode and local auth mode enabled and a presenter selects the `Treasurer` demo persona in the dev toolbar
- **THEN** subsequent requests execute with the `Treasurer` user identity and role permissions

#### Scenario: Startup fails closed on misconfigured production auth mode
- **WHEN** the application starts with debug mode disabled and local auth mode enabled
- **THEN** the application MUST raise a startup configuration error and terminate immediately
