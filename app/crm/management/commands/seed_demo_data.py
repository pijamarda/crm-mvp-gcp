"""Idempotent synthetic Spanish/EU school extra-activities demo dataset seeder."""

from __future__ import annotations

import datetime
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.roles import DEMO_PERSONAS, ensure_role_groups, get_or_provision_workspace_user, set_user_role
from audit.models import AuditAction, AuditLog
from audit.services import record_audit_event
from billing.models import Invoice, InvoiceStatus, Payment, PaymentMethod, SepaMandate
from billing.services import generate_monthly_invoices, record_payment
from crm.models import Activity, Enrollment, EnrollmentStatus, Guardian, Student


def make_synthetic_es_iban(seq: int) -> str:
    """Compute a strictly synthetic Spanish IBAN (fake bank code 9999) with valid ISO 13616 MOD-97 checksum."""
    bban = f"99990000{seq:012d}"
    # ES = 14 28, check digits placeholder 00
    numeric = int(f"{bban}142800")
    check = 98 - (numeric % 97)
    return f"ES{check:02d}{bban}"


SYNTHETIC_ACTIVITIES = [
    ("Football Academy", "Sports", "Mon & Wed 16:30–17:30", "Diego Morales", Decimal("42.00"), 16),
    ("Robotics & Coding", "STEM", "Tue & Thu 16:30–17:45", "Sara Domínguez", Decimal("55.00"), 12),
    ("Piano & Music Theory", "Arts", "Mon & Wed 17:00–18:00", "Beatriz Castro", Decimal("48.00"), 10),
    ("Cambridge English Club", "Languages", "Tue & Thu 16:30–17:30", "Oliver Grant", Decimal("45.00"), 14),
    ("Judo & Self-Defense", "Sports", "Mon & Wed 16:30–17:30", "Kenji Sato", Decimal("38.00"), 14),
    ("Painting & Ceramics", "Arts", "Fri 16:00–17:30", "Clara Iglesias", Decimal("34.00"), 12),
]

SYNTHETIC_FAMILIES = [
    ("María García Fernández", "00001001A", "maria.garcia@ejemplo-familia.es", "+34 600 111 001", "C/ Mayor 12, Madrid", "CAIXESBBXXX", [("Lucas García", "3º Primaria", datetime.date(2018, 4, 12), "None"), ("Sofía García", "1º Primaria", datetime.date(2020, 7, 22), "Peanut allergy")]),
    ("Alejandro Martínez Ruiz", "00001002B", "alejandro.martinez@ejemplo-familia.es", "+34 600 111 002", "Av. Europa 45, Madrid", "BBVAESMMXXX", [("Mateo Martínez", "5º Primaria", datetime.date(2016, 2, 19), "Asthma inhaler in backpack")]),
    ("Laura López Sánchez", "00001003C", "laura.lopez@ejemplo-familia.es", "+34 600 111 003", "C/ Alcalá 210, Madrid", "BSCHESMMXXX", [("Valentina López", "4º Primaria", datetime.date(2017, 9, 5), "None"), ("Martín López", "2º Primaria", datetime.date(2019, 11, 3), "None")]),
    ("David González Pérez", "00001004D", "david.gonzalez@ejemplo-familia.es", "+34 600 111 004", "C/ Goya 88, Madrid", "BKBKESMMXXX", [("Hugo González", "6º Primaria", datetime.date(2015, 6, 15), "Lactose intolerant")]),
    ("Carmen Rodríguez Gómez", "00001005E", "carmen.rodriguez@ejemplo-familia.es", "+34 600 111 005", "Paseo Castellana 120, Madrid", "CAIXESBBXXX", [("Julia Rodríguez", "3º Primaria", datetime.date(2018, 1, 28), "None")]),
    ("Pablo Fernández Díaz", "00001006F", "pablo.fernandez@ejemplo-familia.es", "+34 600 111 006", "C/ Serrano 34, Madrid", "INGDESMMXXX", [("Leo Fernández", "1º ESO", datetime.date(2014, 10, 9), "None"), ("Emma Fernández", "4º Primaria", datetime.date(2017, 3, 14), "None")]),
    ("Ana Moreno Álvarez", "00001007G", "ana.moreno@ejemplo-familia.es", "+34 600 111 007", "C/ Velázquez 62, Madrid", "BSABESBBXXX", [("Daniel Moreno", "2º Primaria", datetime.date(2019, 5, 30), "Gluten sensitivity")]),
    ("Sergio Jiménez Romero", "00001008H", "sergio.jimenez@ejemplo-familia.es", "+34 600 111 008", "Av. América 19, Madrid", "BBVAESMMXXX", [("Paula Jiménez", "5º Primaria", datetime.date(2016, 8, 11), "None")]),
    ("Isabel Muñoz Navarro", "00001009J", "isabel.munoz@ejemplo-familia.es", "+34 600 111 009", "C/ O'Donnell 27, Madrid", "CAIXESBBXXX", [("Álvaro Muñoz", "4º Primaria", datetime.date(2017, 12, 2), "None"), ("Lucía Muñoz", "1º Primaria", datetime.date(2020, 4, 17), "None")]),
    ("Rubén Torres Domínguez", "00001010K", "ruben.torres@ejemplo-familia.es", "+34 600 111 010", "C/ Arturo Soria 95, Madrid", "BSCHESMMXXX", [("Adrián Torres", "6º Primaria", datetime.date(2015, 7, 25), "None")]),
    ("Patricia Gil Vázquez", "00001011L", "patricia.gil@ejemplo-familia.es", "+34 600 111 011", "C/ Princesa 51, Madrid", "INGDESMMXXX", [("Chloe Gil", "3º Primaria", datetime.date(2018, 9, 13), "Bee sting allergy")]),
    ("Óscar Ramos Serrano", "00001012M", "oscar.ramos@ejemplo-familia.es", "+34 600 111 012", "C/ Bravo Murillo 140, Madrid", "BKBKESMMXXX", [("Izan Ramos", "2º Primaria", datetime.date(2019, 2, 7), "None"), ("Noa Ramos", "5º Primaria", datetime.date(2016, 11, 20), "None")]),
    ("Nuria Blanco Molina", "00001013N", "nuria.blanco@ejemplo-familia.es", "+34 600 111 013", "Av. Reina Victoria 8, Madrid", "CAIXESBBXXX", [("Marcos Blanco", "1º ESO", datetime.date(2014, 3, 29), "None")]),
    ("Raúl Ortega Delgado", "00001014P", "raul.ortega@ejemplo-familia.es", "+34 600 111 014", "C/ López de Hoyos 73, Madrid", "BBVAESMMXXX", [("Valeria Ortega", "4º Primaria", datetime.date(2017, 5, 6), "None")]),
    ("Beatriz Castro Morales", "00001015Q", "beatriz.castro@ejemplo-familia.es", "+34 600 111 015", "C/ Fuencarral 112, Madrid", "BSABESBBXXX", [("Nicolás Castro", "3º Primaria", datetime.date(2018, 10, 18), "None"), ("Carla Castro", "6º Primaria", datetime.date(2015, 1, 8), "None")]),
]


class Command(BaseCommand):
    help = "Idempotently seed realistic synthetic Spanish/EU school CRM demo data (zero real PII)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-empty",
            action="store_true",
            help="Only seed when no Guardians exist yet (preserves local UI edits across dev restarts).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if options.get("if_empty") and Guardian.objects.exists():
            self.stdout.write("Database already contains families; skipping --if-empty demo seed.")
            return

        ensure_role_groups()

        # 1. Seed the 4 demo Workspace staff accounts
        staff_users = {}
        for persona in DEMO_PERSONAS:
            user = get_or_provision_workspace_user(
                persona["email"],
                default_role=persona["role"],
                first_name=persona["first_name"],
                last_name=persona["last_name"],
            )
            set_user_role(user, persona["role"])
            staff_users[persona["role"]] = user

        # 2. Seed extra-curricular activities
        activities = []
        for name, category, schedule, instructor, fee, cap in SYNTHETIC_ACTIVITIES:
            act, _ = Activity.objects.update_or_create(
                name=name,
                academic_term="2026-2027",
                defaults={
                    "category": category,
                    "schedule_text": schedule,
                    "instructor_name": instructor,
                    "monthly_fee_eur": fee,
                    "max_capacity": cap,
                    "is_active": True,
                },
            )
            activities.append(act)

        # 3. Seed families, students, encrypted SEPA mandates, and enrollments
        all_students = []
        for idx, (full_name, dni, email, phone, address, bic, kids) in enumerate(SYNTHETIC_FAMILIES, start=1):
            guardian, _ = Guardian.objects.update_or_create(
                email=email,
                defaults={
                    "full_name": full_name,
                    "tax_id_dni": dni,
                    "phone": phone,
                    "address": address,
                    "notes": "Migrated from legacy extra-activities Google Sheet (synthetic demo record).",
                    "is_active": True,
                },
            )

            mandate_ref = f"SEPA-2026-{idx:04d}"
            mandate, created = SepaMandate.objects.get_or_create(
                guardian=guardian,
                defaults={
                    "mandate_ref": mandate_ref,
                    "account_holder_name": full_name,
                    "bic": bic,
                    "signed_date": datetime.date(2026, 9, 1),
                    "iban_encrypted": make_synthetic_es_iban(idx),
                    "is_active": True,
                },
            )
            if not created and mandate.mandate_ref != mandate_ref:
                mandate.mandate_ref = mandate_ref
                mandate.save()

            for kid_idx, (st_name, grade, birth_date, allergies) in enumerate(kids):
                student, _ = Student.objects.update_or_create(
                    guardian=guardian,
                    full_name=st_name,
                    defaults={
                        "grade": grade,
                        "birth_date": birth_date,
                        "allergies_medical_notes": allergies,
                        "is_active": True,
                    },
                )
                all_students.append((student, idx, kid_idx))

        for pos, (student, fam_idx, kid_idx) in enumerate(all_students):
            primary_act = activities[pos % len(activities)]
            sibling_discount = Decimal("10.00") if kid_idx > 0 else Decimal("0.00")
            if not Enrollment.objects.filter(student=student, activity=primary_act, status=EnrollmentStatus.ACTIVE).exists():
                status = (
                    EnrollmentStatus.ACTIVE
                    if primary_act.active_enrollment_count < primary_act.max_capacity
                    else EnrollmentStatus.WAITLISTED
                )
                Enrollment.objects.create(
                    student=student,
                    activity=primary_act,
                    status=status,
                    discount_percent=sibling_discount,
                    start_date=datetime.date(2026, 9, 15),
                )

            # Give every third student a second extra-activity
            if fam_idx % 3 == 0 and kid_idx == 0:
                secondary_act = activities[(pos + 2) % len(activities)]
                if not Enrollment.objects.filter(
                    student=student, activity=secondary_act, status=EnrollmentStatus.ACTIVE
                ).exists():
                    if secondary_act.active_enrollment_count < secondary_act.max_capacity:
                        Enrollment.objects.create(
                            student=student,
                            activity=secondary_act,
                            status=EnrollmentStatus.ACTIVE,
                            discount_percent=Decimal("5.00"),
                            start_date=datetime.date(2026, 9, 15),
                        )

        # 4. Idempotently generate two billing periods (2026-09 paid/overdue, 2026-10 mixed)
        if not Invoice.objects.filter(billing_year=2026, billing_month=9).exists():
            generate_monthly_invoices(2026, 9)
        if not Invoice.objects.filter(billing_year=2026, billing_month=10).exists():
            generate_monthly_invoices(2026, 10)

        # Mark September invoices mostly PAID (leave 2 OVERDUE for realistic demo dashboard)
        sept_invoices = list(Invoice.objects.filter(billing_year=2026, billing_month=9).order_by("id"))
        for idx, inv in enumerate(sept_invoices):
            if idx < len(sept_invoices) - 2:
                if not inv.payments.exists():
                    record_payment(
                        inv,
                        amount_eur=inv.total_eur,
                        method=PaymentMethod.SEPA_DD,
                        reference=f"SEPA-202609-{inv.id:04d}",
                    )
            else:
                if inv.status == InvoiceStatus.ISSUED:
                    inv.status = InvoiceStatus.OVERDUE
                    inv.save(update_fields=["status", "updated_at"])

        # Mark half of October invoices PAID and leave half ISSUED (ready for live payment demo!)
        oct_invoices = list(Invoice.objects.filter(billing_year=2026, billing_month=10).order_by("id"))
        for idx, inv in enumerate(oct_invoices):
            if idx % 2 == 0 and not inv.payments.exists():
                record_payment(
                    inv,
                    amount_eur=inv.total_eur,
                    method=PaymentMethod.SEPA_DD if idx % 4 == 0 else PaymentMethod.BANK_TRANSFER,
                    reference=f"SEPA-202610-{inv.id:04d}",
                )

        # 5. Seed a realistic baseline audit event if audit log has no IBAN_REVEALED sample yet
        if not AuditLog.objects.filter(action=AuditAction.IBAN_REVEALED).exists():
            first_mandate = SepaMandate.objects.first()
            if first_mandate:
                record_audit_event(
                    AuditAction.IBAN_REVEALED,
                    actor_email="tesoreria@colegio-demo.es",
                    actor_role="Treasurer",
                    target_type="sepa_mandate",
                    target_id=first_mandate.id,
                    metadata={"reason": "Initial SEPA remittance verification (demo seed)", "masked_iban": first_mandate.masked_iban},
                )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded synthetic demo data: {Guardian.objects.count()} families, "
                f"{Student.objects.count()} students, {Activity.objects.count()} activities, "
                f"{Enrollment.objects.count()} enrollments, {Invoice.objects.count()} invoices, "
                f"{Payment.objects.count()} payments."
            )
        )
