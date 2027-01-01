"""Tests for CRM enrollment capacity rules, HTMX live filtering, CSV migration, and idempotent seeding."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse

from audit.models import AuditAction, AuditLog
from billing.models import Invoice, SepaMandate
from crm.csv_import import commit_csv_import, parse_and_validate_csv
from crm.models import Activity, Enrollment, EnrollmentStatus, Guardian, Student

pytestmark = pytest.mark.django_db


def test_enrollment_capacity_and_duplicate_constraints():
    act = Activity.objects.create(
        name="Small Robotics",
        category="STEM",
        schedule_text="Thu 17:00",
        monthly_fee_eur=Decimal("40.00"),
        max_capacity=1,
    )
    g1 = Guardian.objects.create(full_name="Guardian One", email="g1@ejemplo-familia.es")
    s1 = Student.objects.create(guardian=g1, full_name="Student One", grade="3º Primaria")
    s2 = Student.objects.create(guardian=g1, full_name="Student Two", grade="5º Primaria")

    Enrollment.objects.create(student=s1, activity=act, status=EnrollmentStatus.ACTIVE)

    # Duplicate active enrollment for same student fails
    with pytest.raises(ValidationError, match="already has an active enrollment"):
        Enrollment.objects.create(student=s1, activity=act, status=EnrollmentStatus.ACTIVE)

    # Full capacity blocks active enrollment for another student
    with pytest.raises(ValidationError, match="full capacity"):
        Enrollment.objects.create(student=s2, activity=act, status=EnrollmentStatus.ACTIVE)

    # Waitlisted enrollment is allowed even when full
    waitlisted = Enrollment.objects.create(student=s2, activity=act, status=EnrollmentStatus.WAITLISTED)
    assert waitlisted.status == EnrollmentStatus.WAITLISTED


def test_csv_import_validation_and_atomic_commit():
    Activity.objects.create(
        name="Robotics & Coding", category="STEM", schedule_text="Tue", monthly_fee_eur=Decimal("55.00"), max_capacity=10
    )
    Activity.objects.create(
        name="Painting & Ceramics", category="Arts", schedule_text="Fri", monthly_fee_eur=Decimal("34.00"), max_capacity=10
    )
    Activity.objects.create(
        name="Football Academy", category="Sports", schedule_text="Mon", monthly_fee_eur=Decimal("42.00"), max_capacity=10
    )

    # Malformed CSV row (bad IBAN checksum + unknown activity) must not persist anything
    bad_csv = (
        "guardian_name,guardian_email,guardian_phone,guardian_dni,student_name,student_grade,student_allergies,activity_name,discount_percent,iban\n"
        "Bad Row,bad@ejemplo-familia.es,+34 600,0000A,Kid,2º,None,Unknown Activity,0,ES0099990000000000001001\n"
    )
    bad_preview = parse_and_validate_csv(bad_csv)
    assert bad_preview.can_commit is False
    assert bad_preview.error_count == 1
    with pytest.raises(ValidationError):
        commit_csv_import(bad_csv)
    assert Guardian.objects.count() == 0

    # Valid sample fixture commits atomically with encrypted IBANs
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "legacy_google_sheets_sample.csv"
    csv_text = fixture_path.read_text(encoding="utf-8")
    preview = parse_and_validate_csv(csv_text)
    assert preview.can_commit is True
    assert preview.valid_count == 3

    stats = commit_csv_import(csv_text)
    assert stats["guardians_created"] == 2
    assert stats["students_created"] == 3
    assert stats["enrollments_created"] == 3
    assert SepaMandate.objects.count() == 2
    assert AuditLog.objects.filter(action=AuditAction.CSV_IMPORT).exists()


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_seed_demo_data_idempotent_and_htmx_live_search(client):
    call_command("seed_demo_data")
    counts_first = (
        Guardian.objects.count(),
        Student.objects.count(),
        Activity.objects.count(),
        Enrollment.objects.count(),
        Invoice.objects.count(),
    )
    assert counts_first[0] == 15
    assert counts_first[2] == 6

    # Running a second time produces zero duplicates
    call_command("seed_demo_data")
    counts_second = (
        Guardian.objects.count(),
        Student.objects.count(),
        Activity.objects.count(),
        Enrollment.objects.count(),
        Invoice.objects.count(),
    )
    assert counts_first == counts_second

    # --if-empty preserves local edits when database is already populated
    sample_guardian = Guardian.objects.first()
    sample_guardian.phone = "+34 699 999 999"
    sample_guardian.save(update_fields=["phone"])
    call_command("seed_demo_data", if_empty=True)
    sample_guardian.refresh_from_db()
    assert sample_guardian.phone == "+34 699 999 999"

    # Dashboard & live HTMX family search work cleanly
    dash = client.get(reverse("crm:dashboard"))
    assert dash.status_code == 200
    assert b"Operations Dashboard" in dash.content

    htmx_search = client.get(reverse("crm:family_list") + "?q=Garc", HTTP_HX_REQUEST="true")
    assert htmx_search.status_code == 200
    assert "María García Fernández".encode("utf-8") in htmx_search.content
    assert b"<!DOCTYPE html>" not in htmx_search.content


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_csv_preview_encrypts_session_payload_and_enforces_size_limit(client):
    import base64
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.db import connection

    Activity.objects.create(
        name="Robotics & Coding", category="STEM", schedule_text="Tue", monthly_fee_eur=Decimal("55.00"), max_capacity=10
    )
    Activity.objects.create(
        name="Painting & Ceramics", category="Arts", schedule_text="Fri", monthly_fee_eur=Decimal("34.00"), max_capacity=10
    )
    Activity.objects.create(
        name="Football Academy", category="Sports", schedule_text="Mon", monthly_fee_eur=Decimal("42.00"), max_capacity=10
    )

    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "legacy_google_sheets_sample.csv"
    csv_bytes = fixture_path.read_bytes()
    upload = SimpleUploadedFile("sample.csv", csv_bytes, content_type="text/csv")

    preview_resp = client.post(reverse("crm:csv_import"), {"step": "preview", "csv_file": upload})
    assert preview_resp.status_code == 200
    assert b"ES1599990000000000001001" not in preview_resp.content

    # Inspect raw django_session rows (both raw and Django-decoded): plaintext IBAN must NEVER be present
    from django.contrib.sessions.backends.db import SessionStore

    store = SessionStore()
    with connection.cursor() as cursor:
        cursor.execute("SELECT session_data FROM django_session")
        rows = cursor.fetchall()
    assert rows
    for (session_data,) in rows:
        assert "ES1599990000000000001001" not in session_data
        decoded_dict = store.decode(session_data)
        serialized = str(decoded_dict)
        assert "ES1599990000000000001001" not in serialized
        assert "ES8599990000000000001002" not in serialized
        assert "pending_csv_import" not in decoded_dict

    # Commit succeeds from the MultiFernet-encrypted session payload
    commit_resp = client.post(reverse("crm:csv_import"), {"step": "commit"})
    assert commit_resp.status_code == 302
    assert SepaMandate.objects.count() == 2

    # Oversized (> 2 MB) upload is rejected cleanly
    oversized = SimpleUploadedFile("huge.csv", b"a" * (2 * 1024 * 1024 + 10), content_type="text/csv")
    huge_resp = client.post(reverse("crm:csv_import"), {"step": "preview", "csv_file": oversized})
    assert huge_resp.status_code == 200
    assert b"exceeds the 2 MB maximum" in huge_resp.content
