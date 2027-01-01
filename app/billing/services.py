"""Billing domain services: monthly EUR invoice generation, payment reconciliation, SEPA export."""

from __future__ import annotations

import csv
import datetime
import io
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from audit.models import AuditAction
from audit.services import record_audit_event
from billing.models import Invoice, InvoiceLine, InvoiceStatus, Payment, PaymentMethod
from crm.models import Enrollment, EnrollmentStatus, Guardian


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_csv_cell(value: str) -> str:
    """Prevent spreadsheet formula injection (CSV injection) when opened in Excel or Google Sheets."""
    text = str(value or "")
    stripped = text.lstrip(" ")
    if text.startswith(_FORMULA_PREFIXES) or stripped.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


def _next_invoice_number(year: int, month: int, seq: int) -> str:
    return f"INV-{year:04d}-{month:02d}-{seq:04d}"


@transaction.atomic
def generate_monthly_invoices(year: int, month: int, *, request=None) -> dict[str, int]:
    """Idempotently generate one itemized EUR invoice per guardian with active enrollments."""
    due_day = 10
    due_date = datetime.date(year, month, due_day)

    existing_guardian_ids = set(
        Invoice.objects.filter(billing_year=year, billing_month=month)
        .exclude(status=InvoiceStatus.CANCELLED)
        .values_list("guardian_id", flat=True)
    )
    seq = Invoice.objects.filter(billing_year=year, billing_month=month).count()

    guardians = (
        Guardian.objects.filter(is_active=True, students__enrollments__status=EnrollmentStatus.ACTIVE)
        .distinct()
        .order_by("id")
    )

    created_count = 0
    skipped_count = 0

    for guardian in guardians:
        if guardian.id in existing_guardian_ids:
            skipped_count += 1
            continue

        active_enrollments = (
            Enrollment.objects.select_related("student", "activity")
            .filter(
                student__guardian=guardian,
                student__is_active=True,
                activity__is_active=True,
                status=EnrollmentStatus.ACTIVE,
            )
            .order_by("student__full_name", "activity__name")
        )
        if not active_enrollments.exists():
            continue

        seq += 1
        invoice_number = _next_invoice_number(year, month, seq)
        while Invoice.objects.filter(invoice_number=invoice_number).exists():
            seq += 1
            invoice_number = _next_invoice_number(year, month, seq)

        invoice = Invoice.objects.create(
            invoice_number=invoice_number,
            guardian=guardian,
            billing_year=year,
            billing_month=month,
            due_date=due_date,
            status=InvoiceStatus.ISSUED,
        )
        total = Decimal("0.00")
        for enr in active_enrollments:
            net = enr.monthly_net_fee_eur
            InvoiceLine.objects.create(
                invoice=invoice,
                enrollment=enr,
                description=f"{enr.student.full_name} — {enr.activity.name} ({year:04d}-{month:02d})",
                unit_fee_eur=enr.activity.monthly_fee_eur,
                discount_percent=enr.discount_percent,
                line_total_eur=net,
            )
            total += net

        invoice.total_eur = total
        invoice.save(update_fields=["total_eur", "updated_at"])
        created_count += 1

    record_audit_event(
        AuditAction.INVOICE_BATCH_GENERATED,
        request=request,
        target_type="invoice_batch",
        target_id=f"{year:04d}-{month:02d}",
        metadata={"created": created_count, "skipped": skipped_count},
    )
    return {"created": created_count, "skipped": skipped_count}


@transaction.atomic
def record_payment(
    invoice: Invoice,
    *,
    amount_eur: Decimal,
    method: str = PaymentMethod.SEPA_DD,
    reference: str = "",
    request=None,
) -> Payment:
    user = getattr(request, "user", None) if request else None
    payment = Payment.objects.create(
        invoice=invoice,
        amount_eur=amount_eur,
        method=method,
        reference=reference or f"PAY-{invoice.invoice_number}",
        paid_at=timezone.now(),
        recorded_by=user if (user and user.is_authenticated) else None,
    )
    invoice.refresh_payment_status()

    record_audit_event(
        AuditAction.PAYMENT_RECORDED,
        request=request,
        target_type="invoice",
        target_id=invoice.invoice_number,
        metadata={
            "payment_id": payment.id,
            "amount_eur": str(amount_eur),
            "method": method,
            "invoice_status": invoice.status,
        },
    )
    return payment


def export_sepa_remittance_csv(
    *,
    year: int | None = None,
    month: int | None = None,
    include_full_iban: bool = False,
    request=None,
) -> str:
    """Build a SEPA remittance CSV for unpaid ISSUED/OVERDUE invoices and write an audit log entry."""
    qs = (
        Invoice.objects.select_related("guardian", "guardian__sepa_mandate")
        .filter(status__in=[InvoiceStatus.ISSUED, InvoiceStatus.OVERDUE])
        .order_by("invoice_number")
    )
    if year:
        qs = qs.filter(billing_year=year)
    if month:
        qs = qs.filter(billing_month=month)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "invoice_number",
            "billing_period",
            "due_date",
            "guardian_name",
            "mandate_ref",
            "account_holder",
            "iban",
            "bic",
            "amount_due_eur",
            "status",
        ]
    )

    row_count = 0
    for inv in qs:
        mandate = getattr(inv.guardian, "sepa_mandate", None)
        if mandate and mandate.is_active:
            iban_col = mandate.get_plaintext_iban(formatted=False) if include_full_iban else mandate.masked_iban
            mandate_ref = mandate.mandate_ref
            holder = mandate.account_holder_name
            bic = mandate.bic
        else:
            iban_col = "NO_ACTIVE_MANDATE"
            mandate_ref = ""
            holder = inv.guardian.full_name
            bic = ""

        writer.writerow(
            [
                _sanitize_csv_cell(inv.invoice_number),
                inv.billing_period,
                inv.due_date.isoformat(),
                _sanitize_csv_cell(inv.guardian.full_name),
                _sanitize_csv_cell(mandate_ref),
                _sanitize_csv_cell(holder),
                iban_col,
                _sanitize_csv_cell(bic),
                f"{inv.balance_due_eur:.2f}",
                inv.status,
            ]
        )
        row_count += 1

    record_audit_event(
        AuditAction.SEPA_EXPORT,
        request=request,
        target_type="sepa_remittance",
        target_id=f"{year or 'all'}-{month or 'all'}",
        metadata={
            "row_count": row_count,
            "include_full_iban": include_full_iban,
        },
    )
    return buf.getvalue()
