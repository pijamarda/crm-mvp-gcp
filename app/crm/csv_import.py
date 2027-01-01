"""Legacy Google Sheets CSV migration: dry-run preview validation and atomic commit."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from cryptography.fernet import InvalidToken
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction

from audit.models import AuditAction
from audit.services import record_audit_event
from billing.crypto import mask_iban, validate_sepa_iban
from billing.models import SepaMandate
from crm.models import Activity, Enrollment, EnrollmentStatus, Guardian, Student

MAX_CSV_ROWS = 2000
PENDING_CSV_TTL_SECONDS = 900  # 15 minutes


def encrypt_pending_csv_payload(csv_text: str) -> str:
    """Encrypt validated CSV preview payload with MultiFernet so plaintext IBANs never enter django_session."""
    return settings.FIELD_ENCRYPTION_MULTI_FERNET.encrypt(csv_text.encode("utf-8")).decode("utf-8")


def decrypt_pending_csv_payload(token: str, *, ttl_seconds: int = PENDING_CSV_TTL_SECONDS) -> str:
    """Decrypt and verify TTL on a pending CSV import payload stored in django_session."""
    if not token:
        raise InvalidToken("Empty token")
    return settings.FIELD_ENCRYPTION_MULTI_FERNET.decrypt(token.encode("utf-8"), ttl=ttl_seconds).decode("utf-8")

CSV_HEADERS = [
    "guardian_name",
    "guardian_email",
    "guardian_phone",
    "guardian_dni",
    "student_name",
    "student_grade",
    "student_allergies",
    "activity_name",
    "discount_percent",
    "iban",
]


@dataclass
class ParsedCSVRow:
    row_number: int
    guardian_name: str
    guardian_email: str
    guardian_phone: str
    guardian_dni: str
    student_name: str
    student_grade: str
    student_allergies: str
    activity_name: str
    discount_percent: Decimal = Decimal("0.00")
    normalized_iban: str = ""
    masked_iban: str = ""
    errors: list[str] = field(default_factory=list)


@dataclass
class CSVPreviewResult:
    rows: list[ParsedCSVRow]
    valid_count: int
    error_count: int
    header_errors: list[str]

    @property
    def can_commit(self) -> bool:
        return not self.header_errors and self.error_count == 0 and self.valid_count > 0


def parse_and_validate_csv(csv_text: str) -> CSVPreviewResult:
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    fieldnames = [f.strip() for f in (reader.fieldnames or [])]
    required_cols = {"guardian_name", "guardian_email", "student_name", "activity_name"}
    missing_cols = sorted(required_cols - set(fieldnames))
    if missing_cols:
        return CSVPreviewResult(
            rows=[],
            valid_count=0,
            error_count=0,
            header_errors=[f"Missing required CSV columns: {', '.join(missing_cols)}"],
        )

    known_activities = {a.name.strip().lower(): a for a in Activity.objects.filter(is_active=True)}
    parsed_rows: list[ParsedCSVRow] = []
    valid_count = 0
    error_count = 0

    for idx, raw in enumerate(reader, start=2):
        if len(parsed_rows) >= MAX_CSV_ROWS:
            return CSVPreviewResult(
                rows=[],
                valid_count=0,
                error_count=0,
                header_errors=[f"CSV exceeds maximum allowed limit of {MAX_CSV_ROWS} rows per import."],
            )
        row = ParsedCSVRow(
            row_number=idx,
            guardian_name=(raw.get("guardian_name") or "").strip(),
            guardian_email=(raw.get("guardian_email") or "").strip().lower(),
            guardian_phone=(raw.get("guardian_phone") or "").strip(),
            guardian_dni=(raw.get("guardian_dni") or "").strip().upper(),
            student_name=(raw.get("student_name") or "").strip(),
            student_grade=(raw.get("student_grade") or "").strip() or "Primary",
            student_allergies=(raw.get("student_allergies") or "").strip(),
            activity_name=(raw.get("activity_name") or "").strip(),
        )

        if not row.guardian_name:
            row.errors.append("Missing guardian_name.")
        if not row.guardian_email:
            row.errors.append("Missing guardian_email.")
        else:
            try:
                validate_email(row.guardian_email)
            except ValidationError:
                row.errors.append(f"Invalid guardian_email: '{row.guardian_email}'.")

        if not row.student_name:
            row.errors.append("Missing student_name.")

        if not row.activity_name or row.activity_name.lower() not in known_activities:
            row.errors.append(f"Unknown active activity: '{row.activity_name}'.")

        discount_raw = (raw.get("discount_percent") or "0").strip()
        try:
            discount = Decimal(discount_raw or "0")
            if discount < 0 or discount > 100:
                row.errors.append("discount_percent must be between 0 and 100.")
            else:
                row.discount_percent = discount
        except InvalidOperation:
            row.errors.append(f"Invalid discount_percent: '{discount_raw}'.")

        iban_raw = (raw.get("iban") or "").strip()
        if iban_raw:
            try:
                normalized = validate_sepa_iban(iban_raw)
                row.normalized_iban = normalized
                row.masked_iban = mask_iban(normalized[:2], normalized[-4:])
            except ValidationError as exc:
                row.errors.append(exc.messages[0])

        if row.errors:
            error_count += 1
        else:
            valid_count += 1
        parsed_rows.append(row)

    return CSVPreviewResult(
        rows=parsed_rows,
        valid_count=valid_count,
        error_count=error_count,
        header_errors=[],
    )


@transaction.atomic
def commit_csv_import(csv_text: str, *, request=None) -> dict[str, int]:
    """Validate and atomically import a legacy CSV into Guardians, Students, Enrollments, and encrypted SEPA Mandates."""
    preview = parse_and_validate_csv(csv_text)
    if not preview.can_commit:
        raise ValidationError("CSV contains validation errors and cannot be committed.")

    activities_by_name = {a.name.strip().lower(): a for a in Activity.objects.filter(is_active=True)}
    stats = {
        "guardians_created": 0,
        "guardians_updated": 0,
        "students_created": 0,
        "enrollments_created": 0,
        "enrollments_skipped": 0,
        "mandates_saved": 0,
    }

    for row in preview.rows:
        guardian, created = Guardian.objects.update_or_create(
            email=row.guardian_email,
            defaults={
                "full_name": row.guardian_name,
                "phone": row.guardian_phone,
                "tax_id_dni": row.guardian_dni,
                "is_active": True,
            },
        )
        if created:
            stats["guardians_created"] += 1
        else:
            stats["guardians_updated"] += 1

        student, st_created = Student.objects.get_or_create(
            guardian=guardian,
            full_name=row.student_name,
            defaults={
                "grade": row.student_grade,
                "allergies_medical_notes": row.student_allergies,
                "is_active": True,
            },
        )
        if st_created:
            stats["students_created"] += 1

        if row.normalized_iban:
            mandate = getattr(guardian, "sepa_mandate", None)
            if mandate is None:
                mandate = SepaMandate(
                    guardian=guardian,
                    mandate_ref=f"SEPA-MIG-{guardian.id:05d}",
                    account_holder_name=guardian.full_name,
                )
            mandate.set_iban(row.normalized_iban)
            mandate.save()
            stats["mandates_saved"] += 1

        activity = activities_by_name[row.activity_name.lower()]
        if Enrollment.objects.filter(student=student, activity=activity, status=EnrollmentStatus.ACTIVE).exists():
            stats["enrollments_skipped"] += 1
        else:
            status = (
                EnrollmentStatus.ACTIVE
                if activity.active_enrollment_count < activity.max_capacity
                else EnrollmentStatus.WAITLISTED
            )
            Enrollment.objects.create(
                student=student,
                activity=activity,
                status=status,
                discount_percent=row.discount_percent,
            )
            stats["enrollments_created"] += 1

    record_audit_event(
        AuditAction.CSV_IMPORT,
        request=request,
        target_type="csv_migration",
        target_id="legacy_sheets",
        metadata=stats,
    )
    return stats
