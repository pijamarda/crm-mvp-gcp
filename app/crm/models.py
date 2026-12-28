"""Core school extra-activities CRM models: Guardian, Student, Activity, Enrollment."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Guardian(models.Model):
    full_name = models.CharField(max_length=150)
    tax_id_dni = models.CharField("DNI / NIE", max_length=20, blank=True)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.email})"


class Student(models.Model):
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="students")
    full_name = models.CharField(max_length=150)
    birth_date = models.DateField(null=True, blank=True)
    grade = models.CharField(max_length=40, help_text="e.g., 3º Primaria, 1º ESO")
    allergies_medical_notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["full_name"]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.grade})"


class Activity(models.Model):
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=60, default="Sports")
    schedule_text = models.CharField(max_length=120, help_text="e.g., Mon & Wed 16:30–17:30")
    instructor_name = models.CharField(max_length=120, blank=True)
    academic_term = models.CharField(max_length=32, default="2026-2027")
    monthly_fee_eur = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.00"))],
    )
    max_capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "academic_term"]
        verbose_name_plural = "Activities"
        constraints = [
            models.UniqueConstraint(fields=["name", "academic_term"], name="uniq_activity_name_term")
        ]

    @property
    def active_enrollment_count(self) -> int:
        return self.enrollments.filter(status=EnrollmentStatus.ACTIVE).count()

    @property
    def seats_remaining(self) -> int:
        return max(self.max_capacity - self.active_enrollment_count, 0)

    @property
    def occupancy_percent(self) -> int:
        if not self.max_capacity:
            return 0
        return min(int((self.active_enrollment_count / self.max_capacity) * 100), 100)

    def __str__(self) -> str:
        return f"{self.name} ({self.academic_term})"


class EnrollmentStatus(models.TextChoices):
    ACTIVE = "ACTIVE", "Active"
    WAITLISTED = "WAITLISTED", "Waitlisted"
    WITHDRAWN = "WITHDRAWN", "Withdrawn"


class Enrollment(models.Model):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="enrollments")
    activity = models.ForeignKey(Activity, on_delete=models.CASCADE, related_name="enrollments")
    status = models.CharField(
        max_length=16,
        choices=EnrollmentStatus.choices,
        default=EnrollmentStatus.ACTIVE,
        db_index=True,
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0.00")), MaxValueValidator(Decimal("100.00"))],
    )
    start_date = models.DateField(default=timezone.localdate)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "activity"],
                condition=Q(status=EnrollmentStatus.ACTIVE),
                name="uniq_active_enrollment_student_activity",
            )
        ]

    @property
    def monthly_net_fee_eur(self) -> Decimal:
        factor = (Decimal("100.00") - (self.discount_percent or Decimal("0.00"))) / Decimal("100.00")
        return (self.activity.monthly_fee_eur * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    def clean(self) -> None:
        super().clean()
        if not self.activity_id or not self.student_id:
            return

        if self.status == EnrollmentStatus.ACTIVE:
            duplicate_qs = Enrollment.objects.filter(
                student_id=self.student_id,
                activity_id=self.activity_id,
                status=EnrollmentStatus.ACTIVE,
            )
            if self.pk:
                duplicate_qs = duplicate_qs.exclude(pk=self.pk)
            if duplicate_qs.exists():
                raise ValidationError(
                    "This student already has an active enrollment in this activity for the current term."
                )

            active_qs = Enrollment.objects.filter(
                activity_id=self.activity_id,
                status=EnrollmentStatus.ACTIVE,
            )
            if self.pk:
                active_qs = active_qs.exclude(pk=self.pk)
            if active_qs.count() >= self.activity.max_capacity:
                raise ValidationError(
                    f"{self.activity.name} is at full capacity ({self.activity.max_capacity} seats). "
                    "Choose Waitlisted status instead."
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.student.full_name} -> {self.activity.name} [{self.status}]"
