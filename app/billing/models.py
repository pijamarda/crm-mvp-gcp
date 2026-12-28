"""SEPA Direct Debit mandates (encrypted IBAN), monthly EUR invoices, and payments."""

from __future__ import annotations

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q, Sum
from django.utils import timezone

from billing.crypto import (
    EncryptedIBANField,
    decrypt_iban_value,
    encrypt_iban_value,
    format_iban_groups,
    mask_iban,
    validate_sepa_iban,
)


class SepaMandate(models.Model):
    guardian = models.OneToOneField(
        "crm.Guardian",
        on_delete=models.CASCADE,
        related_name="sepa_mandate",
    )
    mandate_ref = models.CharField(max_length=40, unique=True)
    account_holder_name = models.CharField(max_length=150)
    iban_encrypted = EncryptedIBANField()
    iban_country = models.CharField(max_length=2, editable=False)
    iban_last4 = models.CharField(max_length=4, editable=False)
    bic = models.CharField(max_length=11, blank=True)
    signed_date = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["guardian__full_name"]
        verbose_name = "SEPA Direct Debit Mandate"
        verbose_name_plural = "SEPA Direct Debit Mandates"

    def set_iban(self, raw_iban: str) -> None:
        normalized = validate_sepa_iban(raw_iban)
        self.iban_country = normalized[:2]
        self.iban_last4 = normalized[-4:]
        self.iban_encrypted = encrypt_iban_value(normalized)

    def get_plaintext_iban(self, formatted: bool = True) -> str:
        """Explicitly decrypt the IBAN. Call ONLY inside authorized, audited workflows."""
        plaintext = decrypt_iban_value(self.iban_encrypted)
        return format_iban_groups(plaintext) if formatted else plaintext

    @property
    def masked_iban(self) -> str:
        return mask_iban(self.iban_country, self.iban_last4)

    def save(self, *args, **kwargs):
        # If someone assigned a plaintext IBAN directly, normalize/validate/encrypt before saving
        if self.iban_encrypted and not self.iban_encrypted.startswith("enc:v1:"):
            self.set_iban(self.iban_encrypted)
        elif not self.iban_country or not self.iban_last4:
            plaintext = decrypt_iban_value(self.iban_encrypted)
            self.iban_country = plaintext[:2]
            self.iban_last4 = plaintext[-4:]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.mandate_ref} ({self.masked_iban})"


class InvoiceStatus(models.TextChoices):
    DRAFT = "DRAFT", "Draft"
    ISSUED = "ISSUED", "Issued"
    PAID = "PAID", "Paid"
    OVERDUE = "OVERDUE", "Overdue"
    CANCELLED = "CANCELLED", "Cancelled"


class Invoice(models.Model):
    invoice_number = models.CharField(max_length=32, unique=True)
    guardian = models.ForeignKey(
        "crm.Guardian",
        on_delete=models.PROTECT,
        related_name="invoices",
    )
    billing_year = models.PositiveSmallIntegerField()
    billing_month = models.PositiveSmallIntegerField()
    due_date = models.DateField()
    total_eur = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    status = models.CharField(max_length=16, choices=InvoiceStatus.choices, default=InvoiceStatus.ISSUED, db_index=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-billing_year", "-billing_month", "-invoice_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["guardian", "billing_year", "billing_month"],
                condition=~Q(status=InvoiceStatus.CANCELLED),
                name="uniq_non_cancelled_invoice_per_guardian_month",
            )
        ]

    @property
    def billing_period(self) -> str:
        return f"{self.billing_year:04d}-{self.billing_month:02d}"

    @property
    def paid_amount_eur(self) -> Decimal:
        total = self.payments.aggregate(total=Sum("amount_eur"))["total"]
        return total or Decimal("0.00")

    @property
    def balance_due_eur(self) -> Decimal:
        return max(self.total_eur - self.paid_amount_eur, Decimal("0.00"))

    def recalculate_total(self) -> Decimal:
        total = self.lines.aggregate(total=Sum("line_total_eur"))["total"] or Decimal("0.00")
        self.total_eur = total
        self.save(update_fields=["total_eur", "updated_at"])
        return total

    def refresh_payment_status(self) -> None:
        if self.status == InvoiceStatus.CANCELLED:
            return
        if self.paid_amount_eur >= self.total_eur and self.total_eur > Decimal("0.00"):
            if self.status != InvoiceStatus.PAID:
                self.status = InvoiceStatus.PAID
                self.save(update_fields=["status", "updated_at"])

    def __str__(self) -> str:
        return f"{self.invoice_number} — {self.guardian.full_name} ({self.total_eur} EUR)"


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name="lines")
    enrollment = models.ForeignKey(
        "crm.Enrollment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invoice_lines",
    )
    description = models.CharField(max_length=255)
    unit_fee_eur = models.DecimalField(max_digits=8, decimal_places=2)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("0.00"))
    line_total_eur = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.description} ({self.line_total_eur} EUR)"


class PaymentMethod(models.TextChoices):
    SEPA_DD = "SEPA_DD", "SEPA Direct Debit"
    BANK_TRANSFER = "BANK_TRANSFER", "Bank Transfer"
    CASH = "CASH", "Cash"


class Payment(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.PROTECT, related_name="payments")
    amount_eur = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.SEPA_DD)
    reference = models.CharField(max_length=80, blank=True)
    paid_at = models.DateTimeField(default=timezone.now)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_payments",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-paid_at", "-id"]

    def clean(self) -> None:
        if self.amount_eur is not None and self.amount_eur <= Decimal("0.00"):
            raise ValidationError("Payment amount must be greater than 0.00 EUR.")

    def __str__(self) -> str:
        return f"{self.amount_eur} EUR ({self.get_method_display()}) -> {self.invoice.invoice_number}"
