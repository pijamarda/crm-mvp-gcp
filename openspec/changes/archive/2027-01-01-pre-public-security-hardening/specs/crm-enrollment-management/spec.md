# crm-enrollment-management Delta Specification

## MODIFIED Requirements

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
