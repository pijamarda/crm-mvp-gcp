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
The application SHALL enforce four distinct staff roles—`Admin`, `Treasurer`, `Coordinator`, and `Viewer`—where least-privilege defaults apply to newly provisioned users when Google Groups RBAC is disabled, and only `Admin` users can access the administrative panel.

#### Scenario: Newly authenticated Workspace user receives minimal access without Google Groups RBAC
- **WHEN** `GOOGLE_GROUPS_RBAC_ENABLED` is disabled and an authorized Google Workspace user logs in for the first time without a pre-assigned role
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

### Requirement: Google Groups role resolution via Cloud Identity API
When `GOOGLE_GROUPS_RBAC_ENABLED` is enabled in production IAP mode, the application SHALL resolve every user's CRM role exclusively from configured Google Workspace Groups (`GOOGLE_GROUP_ADMIN`, `GOOGLE_GROUP_TREASURER`, `GOOGLE_GROUP_COORDINATOR`, `GOOGLE_GROUP_VIEWER`) via Cloud Identity Groups API v1 with nested subgroup cycle protection, TTL caching, highest-privilege precedence (`Admin` > `Treasurer` > `Coordinator` > `Viewer`), and `ROLE_CHANGED` audit logging.

#### Scenario: Role promotions and demotions sync automatically from Google Groups
- **WHEN** a user's membership moves between configured CRM Google Groups (e.g., from `Coordinator` to `Admin`, or `Admin` to `Viewer`) and the TTL cache expires
- **THEN** the application automatically updates the user's Django role group, `is_staff`, and `is_superuser` flags to match Google Groups and records a `ROLE_CHANGED` audit event

#### Scenario: Nested Google Groups resolve with cycle protection
- **WHEN** a configured CRM role Google Group contains a nested subgroup (including cyclic subgroup references)
- **THEN** the application recursively resolves member emails across paginated responses without infinite loops and assigns the highest-privilege matching role

#### Scenario: Startup fails closed when Google Groups RBAC has no configured groups
- **WHEN** the application starts in production IAP mode with `GOOGLE_GROUPS_RBAC_ENABLED=True` and no `GOOGLE_GROUP_*` email configured
- **THEN** the application MUST raise `ImproperlyConfigured` and refuse to start

### Requirement: Fail-closed access revocation and break-glass recovery
When `GOOGLE_GROUPS_RBAC_ENABLED` is enabled, the application MUST strip privileges and deny users removed from all configured CRM Google Groups, MUST fail closed with HTTP 503 if Cloud Identity is unreachable, and SHALL allow configured `BREAK_GLASS_ADMIN_EMAILS` emergency `Admin` access with warning logs and a visible UI banner.

#### Scenario: User removed from all CRM Google Groups is denied and stripped of privileges
- **WHEN** a non-break-glass user authenticated by IAP is not a member of any configured CRM role group
- **THEN** the application MUST strip any previously assigned CRM role groups and Django Admin flags from that user, record an `UNAUTHORIZED_ACCESS_ATTEMPT` audit event, and reject the request with HTTP 403 Forbidden

#### Scenario: Cloud Identity API outage fails closed for regular users
- **WHEN** the Cloud Identity Groups API is unreachable or returns an error during role resolution for a non-break-glass user
- **THEN** the application MUST reject the request with HTTP 503 Service Unavailable and MUST NOT silently grant access based on stale local privileges

#### Scenario: Break-glass admin retains emergency access during group misconfiguration or API outage
- **WHEN** an IAP-authenticated user whose email is listed in `BREAK_GLASS_ADMIN_EMAILS` signs in while the Cloud Identity Groups API is unavailable or their account is absent from all configured role groups
- **THEN** the application grants `Admin` access, logs a warning, and renders a prominent `BREAK-GLASS ADMIN` banner in the UI

### Requirement: Read-only role and group lock in Django Admin
When `GOOGLE_GROUPS_RBAC_ENABLED` is enabled, the application SHALL lock `Group` management and `User` role/permission/staff/superuser fields read-only in Django Admin (both in forms and on save), while preserving `User.is_active` as an emergency kill-switch.

#### Scenario: Role and group edits are locked in Django Admin
- **WHEN** `GOOGLE_GROUPS_RBAC_ENABLED` is enabled and an `Admin` opens Django Admin
- **THEN** `Group` objects cannot be added, modified, or deleted, new `User` creation is disabled, and `groups`, `user_permissions`, `is_staff`, and `is_superuser` fields are enforced read-only both in the form and on save

#### Scenario: Deactivating a user blocks access immediately even if still in a Google Group
- **WHEN** an `Admin` sets `is_active = False` on a user account in Django Admin while that user remains in a configured CRM Google Group
- **THEN** subsequent IAP-authenticated requests from that user MUST be rejected with HTTP 403 Forbidden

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
