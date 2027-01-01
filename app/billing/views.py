"""Billing views: invoices, batch generation, payment recording, audited IBAN reveal, SEPA export."""

from __future__ import annotations

from decimal import Decimal

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from accounts.roles import ALL_ROLES, ROLE_ADMIN, ROLE_TREASURER, role_required
from audit.models import AuditAction
from audit.services import record_audit_event
from billing.forms import GenerateInvoicesForm, RecordPaymentForm, SepaMandateForm
from billing.models import Invoice, InvoiceStatus, PaymentMethod, SepaMandate
from billing.services import export_sepa_remittance_csv, generate_monthly_invoices, record_payment
from crm.models import Guardian


@role_required(*ALL_ROLES)
def invoice_list(request: HttpRequest) -> HttpResponse:
    qs = Invoice.objects.select_related("guardian", "guardian__sepa_mandate").prefetch_related("payments", "lines")
    q = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()
    period_filter = request.GET.get("period", "").strip()

    if q:
        qs = qs.filter(Q(invoice_number__icontains=q) | Q(guardian__full_name__icontains=q))
    if status_filter:
        qs = qs.filter(status=status_filter)
    if period_filter and "-" in period_filter:
        try:
            year_s, month_s = period_filter.split("-", 1)
            qs = qs.filter(billing_year=int(year_s), billing_month=int(month_s))
        except ValueError:
            pass

    periods = (
        Invoice.objects.values_list("billing_year", "billing_month")
        .distinct()
        .order_by("-billing_year", "-billing_month")
    )
    period_choices = [f"{y:04d}-{m:02d}" for y, m in periods]

    context = {
        "invoices": qs[:100],
        "statuses": InvoiceStatus.choices,
        "period_choices": period_choices,
        "query": q,
        "selected_status": status_filter,
        "selected_period": period_filter,
        "generate_form": GenerateInvoicesForm(),
        "payment_methods": PaymentMethod.choices,
        "active_nav": "billing",
    }
    if request.headers.get("HX-Request"):
        return render(request, "billing/_invoice_table.html", context)
    return render(request, "billing/invoice_list.html", context)


@require_POST
@role_required(ROLE_ADMIN, ROLE_TREASURER)
def generate_batch_view(request: HttpRequest) -> HttpResponse:
    form = GenerateInvoicesForm(request.POST)
    if form.is_valid():
        year = int(form.cleaned_data["billing_year"])
        month = int(form.cleaned_data["billing_month"])
        result = generate_monthly_invoices(year, month, request=request)
        messages.success(
            request,
            f"Billing batch {year:04d}-{month:02d}: created {result['created']} invoices (skipped {result['skipped']} existing).",
        )
    else:
        messages.error(request, "Invalid billing year or month.")
    return redirect("billing:invoice_list")


@require_POST
@role_required(ROLE_ADMIN, ROLE_TREASURER)
def record_payment_view(request: HttpRequest, invoice_id: int) -> HttpResponse:
    invoice = get_object_or_404(Invoice.objects.select_related("guardian"), pk=invoice_id)
    amount_raw = request.POST.get("amount_eur") or str(invoice.balance_due_eur or invoice.total_eur)
    form = RecordPaymentForm(
        {
            "amount_eur": amount_raw,
            "method": request.POST.get("method", PaymentMethod.SEPA_DD),
            "reference": request.POST.get("reference", ""),
        }
    )
    if form.is_valid():
        record_payment(
            invoice,
            amount_eur=form.cleaned_data["amount_eur"],
            method=form.cleaned_data["method"],
            reference=form.cleaned_data["reference"],
            request=request,
        )
        invoice.refresh_from_db()
        if request.headers.get("HX-Request"):
            return render(
                request,
                "billing/_invoice_row.html",
                {"invoice": invoice, "payment_methods": PaymentMethod.choices},
            )
        messages.success(request, f"Payment recorded for {invoice.invoice_number}.")
    else:
        messages.error(request, "Could not record payment: please enter a valid EUR amount.")

    return redirect("billing:invoice_list")


@role_required(ROLE_ADMIN, ROLE_TREASURER)
def mandate_edit(request: HttpRequest, guardian_id: int) -> HttpResponse:
    guardian = get_object_or_404(Guardian, pk=guardian_id)
    mandate = getattr(guardian, "sepa_mandate", None)
    if request.method == "POST":
        form = SepaMandateForm(request.POST, instance=mandate)
        if form.is_valid():
            saved = form.save(commit=False)
            saved.guardian = guardian
            saved.save()
            record_audit_event(
                AuditAction.IBAN_UPDATED,
                request=request,
                target_type="sepa_mandate",
                target_id=saved.id,
                metadata={"guardian_id": guardian.id, "mandate_ref": saved.mandate_ref, "last4": saved.iban_last4},
            )
            messages.success(request, f"SEPA mandate saved ({saved.masked_iban}).")
            return redirect("crm:family_detail", pk=guardian.id)
    else:
        initial = {}
        if not mandate:
            initial = {
                "mandate_ref": f"SEPA-{guardian.id:05d}",
                "account_holder_name": guardian.full_name,
            }
        form = SepaMandateForm(instance=mandate, initial=initial)

    return render(
        request,
        "billing/mandate_form.html",
        {
            "guardian": guardian,
            "mandate": mandate,
            "form": form,
            "active_nav": "families",
        },
    )


@never_cache
@require_POST
@role_required(ROLE_ADMIN, ROLE_TREASURER)
def reveal_iban(request: HttpRequest, mandate_id: int) -> HttpResponse:
    """Explicitly decrypt and return IBAN fragment for Admin/Treasurer with atomic audit logging."""
    mandate = get_object_or_404(SepaMandate.objects.select_related("guardian"), pk=mandate_id)
    with transaction.atomic():
        plaintext_formatted = mandate.get_plaintext_iban(formatted=True)
        record_audit_event(
            AuditAction.IBAN_REVEALED,
            request=request,
            target_type="sepa_mandate",
            target_id=mandate.id,
            metadata={
                "guardian_id": mandate.guardian_id,
                "mandate_ref": mandate.mandate_ref,
                "masked_iban": mandate.masked_iban,
            },
        )

    response = render(
        request,
        "billing/_iban_revealed.html",
        {"mandate": mandate, "plaintext_iban": plaintext_formatted},
    )
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response["Pragma"] = "no-cache"
    return response


@require_GET
@role_required(*ALL_ROLES)
def mask_iban_fragment(request: HttpRequest, mandate_id: int) -> HttpResponse:
    """Return the masked IBAN fragment to hide a previously revealed IBAN."""
    mandate = get_object_or_404(SepaMandate, pk=mandate_id)
    return render(request, "billing/_iban_masked.html", {"mandate": mandate})


@require_GET
@role_required(ROLE_ADMIN, ROLE_TREASURER)
def sepa_export_csv(request: HttpRequest) -> HttpResponse:
    period = request.GET.get("period", "").strip()
    include_full_iban = request.GET.get("full_iban", "").lower() in {"1", "true", "yes"}
    year = month = None
    if period and "-" in period:
        try:
            y_s, m_s = period.split("-", 1)
            y_val, m_val = int(y_s), int(m_s)
            if 2000 <= y_val <= 2100 and 1 <= m_val <= 12:
                year, month = y_val, m_val
        except ValueError:
            pass

    safe_period = f"{year:04d}-{month:02d}" if (year and month) else "all"
    csv_content = export_sepa_remittance_csv(
        year=year,
        month=month,
        include_full_iban=include_full_iban,
        request=request,
    )
    suffix = "full" if include_full_iban else "masked"
    filename = f"sepa_remittance_{safe_period}_{suffix}.csv"
    response = HttpResponse(csv_content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store, private"
    return response
