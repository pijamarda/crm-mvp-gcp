# sepa-billing-and-data-protection Specification

## Purpose

Handles European SEPA/IBAN (EUR) payment mandates, monthly invoice generation, and payment reconciliation while protecting bank account details with application-layer authenticated encryption, masked-by-default presentation, role-gated reveal, and immutable audit logging.

## Requirements

### Requirement: SEPA IBAN validation and mandate storage
The system SHALL validate all submitted European IBANs for normalized format, country-specific length, and ISO 13616 MOD-97 checksum before storing a guardian's SEPA Direct Debit mandate (mandate reference, signed date, account holder name, BIC/SWIFT optional, encrypted IBAN, and last-4 digits).

#### Scenario: Valid Spanish SEPA IBAN is accepted and normalized
- **WHEN** an `Admin` or `Treasurer` submits a SEPA mandate with a valid Spanish IBAN (with or without spaces)
- **THEN** the system strips whitespace, validates the MOD-97 checksum, stores the mandate with the last 4 digits indexed separately, and never stores plaintext IBAN in the database

#### Scenario: Invalid IBAN checksum is rejected
- **WHEN** a user submits an IBAN that fails country length or ISO 13616 MOD-97 validation
- **THEN** the system rejects the submission with a clear validation error and persists nothing

### Requirement: Application-layer authenticated encryption for bank accounts
The system MUST encrypt IBAN values at the application layer using authenticated symmetric encryption (e.g., AES-256-GCM or Fernet) with a key injected from environment/Secret Manager (supporting key rotation), so raw database dumps or SQL queries never expose plaintext IBANs, and MUST refuse to start in production (`DEBUG=False`) if configured with a known sample development Fernet key.

#### Scenario: Database column contains only ciphertext
- **WHEN** a SEPA mandate is saved to PostgreSQL and inspected directly via SQL
- **THEN** the stored IBAN column contains authenticated ciphertext that does not contain the plaintext IBAN string

#### Scenario: Missing encryption key fails closed at startup
- **WHEN** the application starts without a valid configured field encryption key
- **THEN** the application MUST refuse to start and emit a configuration error without logging any key material

#### Scenario: Known sample development Fernet key is rejected in production
- **WHEN** the application starts with `DEBUG=False` and `FIELD_ENCRYPTION_KEYS` containing the public `.env.example` sample key
- **THEN** `validate_runtime_security_config` MUST raise `ImproperlyConfigured` and refuse to start

### Requirement: Masked-by-default IBAN display and audited reveal
The system SHALL render all IBANs masked by default (e.g., `ES** **** **** **** **** 1234`) across all list views, detail pages, administrative views, logs, and error outputs, and SHALL allow unmasking only via an explicit authorized POST request by `Admin` or `Treasurer` roles with an immutable audit log entry.

#### Scenario: Standard page load displays only masked IBAN
- **WHEN** any authenticated user (including `Admin` or `Treasurer`) loads a family detail page or billing table
- **THEN** the HTML response contains only the masked IBAN format and MUST NOT embed the full plaintext IBAN in HTML attributes or scripts

#### Scenario: Authorized Treasurer reveals an IBAN with audit logging
- **WHEN** an authenticated `Treasurer` or `Admin` triggers the explicit IBAN reveal action (`POST` with valid CSRF token) on a mandate
- **THEN** the system returns the formatted plaintext IBAN fragment with `Cache-Control: no-store` headers and atomically writes an immutable `IBAN_REVEALED` audit event containing actor email, role, timestamp, target mandate ID, and request correlation ID

#### Scenario: Unauthorized role attempts IBAN reveal
- **WHEN** an authenticated `Coordinator` or `Viewer` sends a `POST` request to the IBAN reveal endpoint
- **THEN** the system MUST return HTTP 403 Forbidden and record an `UNAUTHORIZED_ACCESS_ATTEMPT` audit event

### Requirement: Monthly EUR invoice generation and payment reconciliation
The system SHALL generate idempotent monthly EUR invoices per guardian based on active enrollments (applying any configured sibling discounts), track invoice states (`DRAFT`, `ISSUED`, `PAID`, `OVERDUE`, `CANCELLED`), record payments (SEPA Direct Debit, bank transfer, cash) with payment references and reconciliation timestamps, and sanitize SEPA remittance CSV exports against spreadsheet formula injection and `Content-Disposition` filename injection.

#### Scenario: Generating monthly invoices for a billing period
- **WHEN** a `Treasurer` or `Admin` triggers invoice generation for a given year and month (e.g., `2026-10`)
- **THEN** the system creates one itemized EUR invoice per guardian with active enrollments for that period, skips guardians already invoiced for that period, and logs an `INVOICE_BATCH_GENERATED` audit event

#### Scenario: Recording payment transitions invoice to PAID
- **WHEN** a `Treasurer` or `Admin` records a payment matching the remaining balance of an `ISSUED` or `OVERDUE` invoice
- **THEN** the system persists the payment record, updates the invoice status to `PAID` dynamically in the UI, and records a `PAYMENT_RECORDED` audit event

#### Scenario: Exporting a SEPA remittance summary CSV
- **WHEN** a `Treasurer` or `Admin` exports unpaid `ISSUED` invoices for a billing month
- **THEN** the system downloads a CSV remittance summary (with masked IBANs by default unless an explicit audited full-IBAN remittance export is requested by `Treasurer`/`Admin`) and writes a `SEPA_EXPORT` audit event

#### Scenario: SEPA CSV export neutralizes spreadsheet formulas and sanitizes filenames
- **WHEN** a SEPA remittance CSV is exported containing fields starting with `=`, `+`, `-`, or `@` or an invalid `period` query string containing quotes
- **THEN** leading formula characters are prefixed with `'` and the `Content-Disposition` filename falls back to a safe validated period label

### Requirement: Immutable security audit log
The system SHALL record an append-only audit log for sensitive reads and financial mutations (`IBAN_REVEALED`, `IBAN_UPDATED`, `SEPA_EXPORT`, `INVOICE_BATCH_GENERATED`, `PAYMENT_RECORDED`, `CSV_IMPORT`, `ROLE_CHANGED`, `UNAUTHORIZED_ACCESS_ATTEMPT`) viewable by `Admin` and `Treasurer` roles, MUST validate client IP headers and bound request/target fields against malformed inputs, and MUST prevent editing or deleting audit entries.

#### Scenario: Audit records cannot be edited or deleted in admin
- **WHEN** an `Admin` views the audit log in the CRM UI or administrative panel
- **THEN** the audit entries are displayed in reverse chronological order with filters by actor and event type, and all edit/delete controls are disabled and rejected by the backend

#### Scenario: Malformed forwarding headers and long request paths do not spoof or crash audit logging
- **WHEN** an audited request arrives with malformed or client-prepended `X-Forwarded-For` values, an oversized `X-Cloud-Trace-Context` header, or an unauthorized URL path exceeding 64 characters
- **THEN** the system records the audit event cleanly without raising a database `DataError`, selecting the rightmost valid public IP (or `None` if invalid) and bounding `target_id` and `request_id`
