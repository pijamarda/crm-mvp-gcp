"""Tests for SEPA/IBAN validation, MultiFernet encryption, masked UI, audited reveal, and billing."""

from __future__ import annotations

from decimal import Decimal

import pytest
from cryptography.fernet import Fernet, MultiFernet
from django.core.exceptions import ValidationError
from django.db import connection
from django.test import override_settings
from django.urls import reverse

from audit.models import AuditAction, AuditLog
from billing.crypto import decrypt_iban_value, encrypt_iban_value, validate_sepa_iban
from billing.models import Invoice, InvoiceStatus, PaymentMethod, SepaMandate
from billing.services import generate_monthly_invoices
from crm.models import Activity, Enrollment, Guardian, Student

pytestmark = pytest.mark.django_db

VALID_IBAN = "ES1599990000000000001001"
VALID_IBAN_SPACED = "ES15 9999 0000 0000 0000 1001"


def test_sepa_iban_validation_and_checksum():
    assert validate_sepa_iban(VALID_IBAN_SPACED) == VALID_IBAN

    with pytest.raises(ValidationError):
        validate_sepa_iban("ES0099990000000000001001")  # bad MOD-97 checksum

    with pytest.raises(ValidationError):
        validate_sepa_iban("ES159999")  # invalid ES length


def test_iban_encrypted_in_raw_database_and_supports_key_rotation():
    guardian = Guardian.objects.create(full_name="Test Family", email="enc@ejemplo-familia.es")
    mandate = SepaMandate.objects.create(
        guardian=guardian,
        mandate_ref="SEPA-ENC-001",
        account_holder_name="Test Family",
        iban_encrypted=VALID_IBAN_SPACED,
    )

    with connection.cursor() as cursor:
        cursor.execute("SELECT iban_encrypted, iban_last4 FROM billing_sepamandate WHERE id = %s", [mandate.id])
        raw_ciphertext, last4 = cursor.fetchone()

    assert VALID_IBAN not in raw_ciphertext
    assert "99990000" not in raw_ciphertext
    assert raw_ciphertext.startswith("enc:v1:")
    assert last4 == "1001"
    assert mandate.masked_iban.endswith("1001")
    assert mandate.get_plaintext_iban(formatted=False) == VALID_IBAN

    # Key rotation: prepend a new key and confirm existing ciphertext still decrypts
    old_key = Fernet.generate_key()
    new_key = Fernet.generate_key()
    with override_settings(FIELD_ENCRYPTION_MULTI_FERNET=MultiFernet([Fernet(old_key)])):
        ct = encrypt_iban_value(VALID_IBAN)
    with override_settings(FIELD_ENCRYPTION_MULTI_FERNET=MultiFernet([Fernet(new_key), Fernet(old_key)])):
        assert decrypt_iban_value(ct) == VALID_IBAN


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_iban_masked_by_default_and_audited_reveal_role_gated(client):
    guardian = Guardian.objects.create(full_name="Familia Segura", email="segura@ejemplo-familia.es")
    mandate = SepaMandate.objects.create(
        guardian=guardian,
        mandate_ref="SEPA-MASK-001",
        account_holder_name="Familia Segura",
        iban_encrypted=VALID_IBAN,
    )

    # Admin loads family detail -> must NEVER contain plaintext IBAN
    client.post(reverse("accounts:dev_switch_persona"), {"email": "admin@colegio-demo.es"})
    detail_resp = client.get(reverse("crm:family_detail", args=[guardian.pk]))
    assert detail_resp.status_code == 200
    assert VALID_IBAN.encode() not in detail_resp.content
    assert VALID_IBAN_SPACED.encode() not in detail_resp.content
    assert mandate.masked_iban.encode() in detail_resp.content

    # Coordinator attempts POST reveal -> 403 + UNAUTHORIZED_ACCESS_ATTEMPT audited
    client.post(reverse("accounts:dev_switch_persona"), {"email": "coordinacion@colegio-demo.es"})
    deny_resp = client.post(reverse("billing:reveal_iban", args=[mandate.pk]))
    assert deny_resp.status_code == 403
    assert AuditLog.objects.filter(
        action=AuditAction.UNAUTHORIZED_ACCESS_ATTEMPT,
        actor_email="coordinacion@colegio-demo.es",
    ).exists()

    # Treasurer triggers POST reveal -> 200, Cache-Control: no-store, IBAN_REVEALED audited
    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})
    reveal_resp = client.post(reverse("billing:reveal_iban", args=[mandate.pk]))
    assert reveal_resp.status_code == 200
    assert "no-store" in reveal_resp["Cache-Control"]
    assert VALID_IBAN_SPACED.encode() in reveal_resp.content
    assert AuditLog.objects.filter(
        action=AuditAction.IBAN_REVEALED,
        actor_email="tesoreria@colegio-demo.es",
        target_id=str(mandate.pk),
    ).exists()


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_monthly_invoice_generation_payment_and_sepa_csv_export(client):
    guardian = Guardian.objects.create(full_name="Familia Factura", email="factura@ejemplo-familia.es")
    SepaMandate.objects.create(
        guardian=guardian,
        mandate_ref="SEPA-INV-001",
        account_holder_name="Familia Factura",
        iban_encrypted=VALID_IBAN,
    )
    student = Student.objects.create(guardian=guardian, full_name="Sofía Test", grade="4º Primaria")
    activity = Activity.objects.create(
        name="Chess Club",
        category="STEM",
        schedule_text="Fri 16:30",
        monthly_fee_eur=Decimal("50.00"),
        max_capacity=10,
    )
    Enrollment.objects.create(student=student, activity=activity, discount_percent=Decimal("10.00"))

    res1 = generate_monthly_invoices(2026, 11)
    assert res1 == {"created": 1, "skipped": 0}
    res2 = generate_monthly_invoices(2026, 11)
    assert res2 == {"created": 0, "skipped": 1}

    inv = Invoice.objects.get(guardian=guardian, billing_year=2026, billing_month=11)
    assert inv.total_eur == Decimal("45.00")
    assert inv.status == InvoiceStatus.ISSUED

    # Export masked vs full SEPA CSV as Treasurer
    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})
    masked_csv = client.get(reverse("billing:sepa_export_csv") + "?period=2026-11")
    assert masked_csv.status_code == 200
    assert VALID_IBAN.encode() not in masked_csv.content
    assert b"1001" in masked_csv.content

    full_csv = client.get(reverse("billing:sepa_export_csv") + "?period=2026-11&full_iban=1")
    assert full_csv.status_code == 200
    assert VALID_IBAN.encode() in full_csv.content
    assert AuditLog.objects.filter(action=AuditAction.SEPA_EXPORT).count() == 2

    # Record payment via HTMX endpoint -> transitions to PAID
    pay_resp = client.post(
        reverse("billing:record_payment", args=[inv.pk]),
        {"amount_eur": "45.00", "method": PaymentMethod.SEPA_DD},
        HTTP_HX_REQUEST="true",
    )
    assert pay_resp.status_code == 200
    inv.refresh_from_db()
    assert inv.status == InvoiceStatus.PAID
    assert AuditLog.objects.filter(action=AuditAction.PAYMENT_RECORDED, target_id=inv.invoice_number).exists()


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_sepa_csv_export_prevents_formula_and_header_injection(client):
    guardian = Guardian.objects.create(full_name="=CMD|' /C calc'!A0", email="formula@ejemplo-familia.es")
    SepaMandate.objects.create(
        guardian=guardian,
        mandate_ref="@MANDATE-01",
        account_holder_name="+Malicious Holder",
        bic="-CAIXESBB",
        iban_encrypted=VALID_IBAN,
    )
    student = Student.objects.create(guardian=guardian, full_name="Kid", grade="3º Primaria")
    activity = Activity.objects.create(
        name="Drama Club",
        category="Arts",
        schedule_text="Wed 16:30",
        monthly_fee_eur=Decimal("30.00"),
        max_capacity=10,
    )
    Enrollment.objects.create(student=student, activity=activity)
    generate_monthly_invoices(2026, 12)

    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})
    resp = client.get(reverse("billing:sepa_export_csv") + '?period=2026-xx"%3Bfoo="bar')
    assert resp.status_code == 200
    assert resp["Content-Disposition"] == 'attachment; filename="sepa_remittance_all_masked.csv"'

    body = resp.content.decode("utf-8")
    assert "'=CMD|' /C calc'!A0" in body
    assert "'@MANDATE-01" in body
    assert "'+Malicious Holder" in body
    assert "'-CAIXESBB" in body
