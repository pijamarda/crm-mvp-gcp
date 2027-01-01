# crm-enrollment-management Specification

## Purpose

Manages school extra-curricular families/guardians, students, activities, and enrollments through an interactive staff web interface and administrative panel, supporting synthetic demo seeding and CSV migration from legacy spreadsheets.

## Requirements

### Requirement: Family, guardian, and student records management
The system SHALL store and manage guardian personal data (full name, national ID/DNI/NIE, email, phone, address, emergency notes) linked to one or more students (full name, birth date, school grade, medical/allergy notes) with full create, read, update, and soft-archive operations for authorized roles.

#### Scenario: Coordinator creates a guardian and enrolls a student
- **WHEN** an authenticated `Coordinator` or `Admin` submits a valid guardian record and links a new student with grade and allergy notes
- **THEN** the system persists both records relationally and displays the student on the family detail page

#### Scenario: Viewer attempts to modify guardian or student records
- **WHEN** an authenticated `Viewer` attempts to create, edit, or archive a guardian or student record
- **THEN** the system MUST reject the mutation with HTTP 403 Forbidden

### Requirement: Extra-curricular activity catalog and capacity control
The system SHALL manage extra-curricular activities (name, category, schedule, instructor name, academic term, monthly fee in EUR, maximum capacity, and active status) and enforce enrollment capacity limits.

#### Scenario: Enrolling a student into an activity with available seats
- **WHEN** an authorized staff member enrolls an active student into an active activity whose active enrollment count is below maximum capacity
- **THEN** the system creates an active enrollment with start date and optional sibling discount percentage and decrements remaining seat availability

#### Scenario: Enrolling a student into a full activity is prevented
- **WHEN** an authorized staff member attempts to enroll a student into an activity whose active enrollment count equals its maximum capacity
- **THEN** the system rejects the enrollment with a clear validation message indicating the activity is full and optionally offers waitlisted status

#### Scenario: Duplicate active enrollment is prevented
- **WHEN** an authorized staff member attempts to enroll a student into an activity in which the student already has an active enrollment for the same academic term
- **THEN** the system rejects the duplicate enrollment with a validation error

### Requirement: Interactive dashboard and live-filtered CRM views
The system SHALL provide a responsive staff web interface with a summary dashboard (active students, active activities, occupancy rates, monthly billed vs collected EUR, overdue invoices) and live-filtered list views for families, students, and activities without requiring full page reloads.

#### Scenario: Live search filters families by name or student
- **WHEN** an authenticated user types a partial guardian surname or student name into the families search input
- **THEN** the system returns the filtered HTML table fragment dynamically without reloading the entire page

#### Scenario: Dashboard displays accurate operational metrics
- **WHEN** an authenticated user opens the home dashboard
- **THEN** the system displays current counts of active students, active enrollments, monthly billed EUR, collected EUR, and overdue invoice count

### Requirement: Legacy Google Sheets CSV migration import
The system SHALL provide an authorized CSV import workflow matching a documented legacy spreadsheet format (guardian, student, activity, optional IBAN) with bounded upload size and row count (maximum 2 MB and 2,000 rows), dry-run validation preview, and authenticated `MultiFernet` encryption (with TTL expiration) of any pending preview payload stored in the user session before committing records.

#### Scenario: Valid CSV preview and commit imports records cleanly
- **WHEN** an `Admin` or `Treasurer` uploads a valid UTF-8 CSV file matching the legacy spreadsheet template and confirms after reviewing the preview
- **THEN** the system imports guardians, students, enrollments, and encrypted SEPA mandates atomically and reports created, updated, and skipped row counts

#### Scenario: Malformed CSV rows are reported without partial corruption
- **WHEN** an uploaded CSV contains an invalid IBAN checksum, missing required guardian email, or unknown activity name
- **THEN** the system highlights the exact failing row numbers and errors during preview and MUST NOT persist invalid rows

#### Scenario: Pending CSV preview payload is encrypted in session storage and size-capped
- **WHEN** an `Admin` or `Treasurer` previews a CSV containing SEPA IBANs or uploads a file exceeding 2 MB
- **THEN** `django_session` rows in the database contain only `MultiFernet` ciphertext (never plaintext IBANs) and oversized uploads are rejected with a validation error

### Requirement: Idempotent synthetic demo data seeding
The system SHALL provide a repeatable demo-seeding command that populates realistic, strictly synthetic Spanish/EU school data (demo Workspace staff personas for all four roles, families, students, activities, enrollments, valid-checksum synthetic IBANs, monthly invoices, payments, and sample audit events) without duplicating records on re-runs.

#### Scenario: Running demo seeding twice remains idempotent
- **WHEN** an operator executes the demo data seed command twice consecutively against the same database
- **THEN** the database contains the expected synthetic dataset with zero duplicate guardians, activities, or invoices and zero real personal data

### Requirement: Local fast-iteration GUI development workflow
The repository SHALL provide a zero-rebuild local development environment supporting live template/Python reloading and live Tailwind CSS recompilation (`--watch`) against local PostgreSQL via Docker Compose—plus an optional native Python fallback (using SQLite only when `DEBUG=True` and no PostgreSQL host is configured)—so UI changes can be iterated locally in seconds without rebuilding images or deploying to GCP.

#### Scenario: Editing a template and Tailwind class updates locally without rebuild
- **WHEN** a developer runs the local dev stack (`make dev` / `docker compose up`) and modifies an HTML template with a new Tailwind utility class
- **THEN** the Tailwind watcher recompiles the stylesheet automatically and the live-mounted Django dev server reflects both the template and CSS change on browser refresh without rebuilding the Docker image

#### Scenario: Native local run works without Docker when debug mode is enabled
- **WHEN** a developer runs Django locally with `DEBUG=True`, `AUTH_MODE=dev`, and no `DATABASE_URL` or `DB_HOST` configured
- **THEN** the application uses a local SQLite database file for fast local iteration while production (`DEBUG=False`) continues to require PostgreSQL
