"""Core CRM views: Dashboard, Families, Students, Activities, Enrollments, Legacy CSV Import."""

from __future__ import annotations

import csv
import io
from decimal import Decimal

from cryptography.fernet import InvalidToken
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q, Sum
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.roles import ALL_ROLES, ROLE_ADMIN, ROLE_COORDINATOR, ROLE_TREASURER, role_required
from billing.models import Invoice, InvoiceStatus, Payment
from crm.csv_import import (
    CSV_HEADERS,
    commit_csv_import,
    decrypt_pending_csv_payload,
    encrypt_pending_csv_payload,
    parse_and_validate_csv,
)
from crm.forms import ActivityForm, EnrollmentForm, GuardianForm, LegacyCSVUploadForm, StudentForm
from crm.models import Activity, Enrollment, EnrollmentStatus, Guardian, Student


@role_required(*ALL_ROLES)
def dashboard(request: HttpRequest) -> HttpResponse:
    active_students = Student.objects.filter(is_active=True).count()
    active_families = Guardian.objects.filter(is_active=True).count()
    active_activities = Activity.objects.filter(is_active=True)
    active_enrollments = Enrollment.objects.filter(status=EnrollmentStatus.ACTIVE).count()

    total_capacity = active_activities.aggregate(cap=Sum("max_capacity"))["cap"] or 0
    occupancy_pct = int((active_enrollments / total_capacity) * 100) if total_capacity else 0

    latest_period = (
        Invoice.objects.order_by("-billing_year", "-billing_month")
        .values_list("billing_year", "billing_month")
        .first()
    )
    if latest_period:
        b_year, b_month = latest_period
        period_invoices = Invoice.objects.filter(billing_year=b_year, billing_month=b_month).exclude(
            status=InvoiceStatus.CANCELLED
        )
        monthly_billed = period_invoices.aggregate(total=Sum("total_eur"))["total"] or Decimal("0.00")
        monthly_collected = (
            Payment.objects.filter(invoice__in=period_invoices).aggregate(total=Sum("amount_eur"))["total"]
            or Decimal("0.00")
        )
        period_label = f"{b_year:04d}-{b_month:02d}"
    else:
        monthly_billed = Decimal("0.00")
        monthly_collected = Decimal("0.00")
        period_label = "—"

    overdue_invoices = Invoice.objects.select_related("guardian").filter(status=InvoiceStatus.OVERDUE)[:6]
    overdue_count = Invoice.objects.filter(status=InvoiceStatus.OVERDUE).count()

    activities_summary = active_activities.annotate(
        enrolled_count=Count("enrollments", filter=Q(enrollments__status=EnrollmentStatus.ACTIVE))
    ).order_by("name")

    return render(
        request,
        "crm/dashboard.html",
        {
            "active_students": active_students,
            "active_families": active_families,
            "active_activities_count": active_activities.count(),
            "active_enrollments": active_enrollments,
            "occupancy_pct": occupancy_pct,
            "period_label": period_label,
            "monthly_billed": monthly_billed,
            "monthly_collected": monthly_collected,
            "overdue_count": overdue_count,
            "overdue_invoices": overdue_invoices,
            "activities_summary": activities_summary,
            "active_nav": "dashboard",
        },
    )


@role_required(*ALL_ROLES)
def family_list(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    show_inactive = request.GET.get("inactive", "") == "1"

    qs = Guardian.objects.select_related("sepa_mandate").prefetch_related("students")
    if not show_inactive:
        qs = qs.filter(is_active=True)
    if q:
        qs = qs.filter(
            Q(full_name__icontains=q)
            | Q(email__icontains=q)
            | Q(tax_id_dni__icontains=q)
            | Q(students__full_name__icontains=q)
        ).distinct()

    context = {
        "families": qs[:100],
        "query": q,
        "show_inactive": show_inactive,
        "active_nav": "families",
    }
    if request.headers.get("HX-Request"):
        return render(request, "crm/_family_table.html", context)
    return render(request, "crm/family_list.html", context)


@role_required(*ALL_ROLES)
def family_detail(request: HttpRequest, pk: int) -> HttpResponse:
    guardian = get_object_or_404(
        Guardian.objects.select_related("sepa_mandate").prefetch_related(
            "students__enrollments__activity",
            "invoices__payments",
        ),
        pk=pk,
    )
    mandate = getattr(guardian, "sepa_mandate", None)
    return render(
        request,
        "crm/family_detail.html",
        {
            "guardian": guardian,
            "mandate": mandate,
            "students": guardian.students.all(),
            "invoices": guardian.invoices.all()[:12],
            "active_nav": "families",
        },
    )


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def family_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = GuardianForm(request.POST)
        if form.is_valid():
            guardian = form.save()
            messages.success(request, f"Family '{guardian.full_name}' created.")
            return redirect("crm:family_detail", pk=guardian.pk)
    else:
        form = GuardianForm()
    return render(request, "crm/family_form.html", {"form": form, "title": "New Family / Guardian", "active_nav": "families"})


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def family_edit(request: HttpRequest, pk: int) -> HttpResponse:
    guardian = get_object_or_404(Guardian, pk=pk)
    if request.method == "POST":
        form = GuardianForm(request.POST, instance=guardian)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated '{guardian.full_name}'.")
            return redirect("crm:family_detail", pk=guardian.pk)
    else:
        form = GuardianForm(instance=guardian)
    return render(
        request,
        "crm/family_form.html",
        {"form": form, "guardian": guardian, "title": f"Edit {guardian.full_name}", "active_nav": "families"},
    )


@require_POST
@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def family_toggle_archive(request: HttpRequest, pk: int) -> HttpResponse:
    guardian = get_object_or_404(Guardian, pk=pk)
    guardian.is_active = not guardian.is_active
    guardian.save(update_fields=["is_active", "updated_at"])
    state = "reactivated" if guardian.is_active else "archived"
    messages.success(request, f"Family '{guardian.full_name}' {state}.")
    return redirect("crm:family_detail", pk=guardian.pk)


@role_required(*ALL_ROLES)
def student_list(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    qs = Student.objects.select_related("guardian").prefetch_related("enrollments__activity").filter(is_active=True)
    if q:
        qs = qs.filter(Q(full_name__icontains=q) | Q(grade__icontains=q) | Q(guardian__full_name__icontains=q))
    context = {"students": qs[:100], "query": q, "active_nav": "students"}
    if request.headers.get("HX-Request"):
        return render(request, "crm/_student_table.html", context)
    return render(request, "crm/student_list.html", context)


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def student_create(request: HttpRequest) -> HttpResponse:
    guardian_id = request.GET.get("guardian")
    initial = {"guardian": guardian_id} if guardian_id else {}
    if request.method == "POST":
        form = StudentForm(request.POST)
        if form.is_valid():
            student = form.save()
            messages.success(request, f"Student '{student.full_name}' added.")
            return redirect("crm:family_detail", pk=student.guardian_id)
    else:
        form = StudentForm(initial=initial)
    return render(request, "crm/student_form.html", {"form": form, "title": "Add Student", "active_nav": "students"})


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def student_edit(request: HttpRequest, pk: int) -> HttpResponse:
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        form = StudentForm(request.POST, instance=student)
        if form.is_valid():
            form.save()
            messages.success(request, f"Student '{student.full_name}' updated.")
            return redirect("crm:family_detail", pk=student.guardian_id)
    else:
        form = StudentForm(instance=student)
    return render(request, "crm/student_form.html", {"form": form, "title": f"Edit {student.full_name}", "active_nav": "students"})


@role_required(*ALL_ROLES)
def activity_list(request: HttpRequest) -> HttpResponse:
    q = request.GET.get("q", "").strip()
    qs = Activity.objects.annotate(
        enrolled_count=Count("enrollments", filter=Q(enrollments__status=EnrollmentStatus.ACTIVE)),
        waitlist_count=Count("enrollments", filter=Q(enrollments__status=EnrollmentStatus.WAITLISTED)),
    )
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(category__icontains=q) | Q(instructor_name__icontains=q))
    context = {"activities": qs, "query": q, "active_nav": "activities"}
    if request.headers.get("HX-Request"):
        return render(request, "crm/_activity_cards.html", context)
    return render(request, "crm/activity_list.html", context)


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def activity_create(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        form = ActivityForm(request.POST)
        if form.is_valid():
            act = form.save()
            messages.success(request, f"Activity '{act.name}' created.")
            return redirect("crm:activity_list")
    else:
        form = ActivityForm()
    return render(request, "crm/activity_form.html", {"form": form, "title": "New Extra-Activity", "active_nav": "activities"})


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def activity_edit(request: HttpRequest, pk: int) -> HttpResponse:
    activity = get_object_or_404(Activity, pk=pk)
    if request.method == "POST":
        form = ActivityForm(request.POST, instance=activity)
        if form.is_valid():
            form.save()
            messages.success(request, f"Activity '{activity.name}' updated.")
            return redirect("crm:activity_list")
    else:
        form = ActivityForm(instance=activity)
    return render(request, "crm/activity_form.html", {"form": form, "title": f"Edit {activity.name}", "active_nav": "activities"})


@role_required(ROLE_ADMIN, ROLE_COORDINATOR)
def enrollment_create(request: HttpRequest) -> HttpResponse:
    initial = {}
    if request.GET.get("student"):
        initial["student"] = request.GET["student"]
    if request.GET.get("activity"):
        initial["activity"] = request.GET["activity"]

    if request.method == "POST":
        form = EnrollmentForm(request.POST)
        if form.is_valid():
            enrollment = form.save()
            messages.success(request, f"Enrolled {enrollment.student.full_name} in {enrollment.activity.name}.")
            return redirect("crm:family_detail", pk=enrollment.student.guardian_id)
    else:
        form = EnrollmentForm(initial=initial)
    return render(request, "crm/enrollment_form.html", {"form": form, "active_nav": "activities"})


@role_required(ROLE_ADMIN, ROLE_TREASURER)
def csv_import_view(request: HttpRequest) -> HttpResponse:
    preview = None
    csv_text = ""

    if request.method == "POST":
        action = request.POST.get("step", "preview")
        if action == "commit":
            encrypted_token = request.session.get("pending_csv_import_enc", "")
            request.session.pop("pending_csv_import", None)
            if not encrypted_token:
                messages.error(request, "No pending CSV import found. Please upload and preview first.")
                return redirect("crm:csv_import")
            try:
                csv_text = decrypt_pending_csv_payload(encrypted_token)
            except InvalidToken:
                request.session.pop("pending_csv_import_enc", None)
                messages.error(request, "Pending CSV preview expired or is invalid. Please upload and preview again.")
                return redirect("crm:csv_import")
            try:
                stats = commit_csv_import(csv_text, request=request)
                request.session.pop("pending_csv_import_enc", None)
                messages.success(
                    request,
                    (
                        f"Legacy CSV imported: {stats['guardians_created']} guardians created, "
                        f"{stats['students_created']} students created, "
                        f"{stats['enrollments_created']} enrollments created, "
                        f"{stats['mandates_saved']} encrypted SEPA mandates saved."
                    ),
                )
                return redirect("crm:family_list")
            except ValidationError as exc:
                messages.error(request, exc.messages[0])
                preview = parse_and_validate_csv(csv_text)
        else:
            form = LegacyCSVUploadForm(request.POST, request.FILES)
            if form.is_valid():
                uploaded = form.cleaned_data["csv_file"]
                try:
                    csv_text = uploaded.read().decode("utf-8")
                except UnicodeDecodeError:
                    messages.error(request, "CSV file must be UTF-8 encoded.")
                else:
                    preview = parse_and_validate_csv(csv_text)
                    request.session.pop("pending_csv_import", None)
                    if preview.can_commit:
                        request.session["pending_csv_import_enc"] = encrypt_pending_csv_payload(csv_text)
                    else:
                        request.session.pop("pending_csv_import_enc", None)
    else:
        form = LegacyCSVUploadForm()

    if request.method == "POST" and "form" not in locals():
        form = LegacyCSVUploadForm()

    return render(
        request,
        "crm/csv_import.html",
        {
            "form": form,
            "preview": preview,
            "active_nav": "import",
        },
    )


@require_GET
@role_required(ROLE_ADMIN, ROLE_TREASURER)
def csv_template_download(request: HttpRequest) -> HttpResponse:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADERS)
    writer.writerow(
        [
            "Marta Serrano López",
            "marta.serrano@ejemplo-familia.es",
            "+34 611 223 344",
            "00001234A",
            "Hugo Serrano",
            "3º Primaria",
            "None",
            "Robotics & Coding",
            "0",
            "ES1599990000000000001001",
        ]
    )
    response = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="legacy_google_sheets_template.csv"'
    return response
