"""Append-only immutable audit log for security and financial accountability."""

from __future__ import annotations

from django.core.exceptions import PermissionDenied
from django.db import models


class AuditAction(models.TextChoices):
    IBAN_REVEALED = "IBAN_REVEALED", "IBAN Revealed"
    IBAN_UPDATED = "IBAN_UPDATED", "IBAN Created/Updated"
    SEPA_EXPORT = "SEPA_EXPORT", "SEPA Remittance Exported"
    INVOICE_BATCH_GENERATED = "INVOICE_BATCH_GENERATED", "Monthly Invoices Generated"
    PAYMENT_RECORDED = "PAYMENT_RECORDED", "Payment Recorded"
    CSV_IMPORT = "CSV_IMPORT", "Legacy CSV Imported"
    ROLE_CHANGED = "ROLE_CHANGED", "User Role Changed"
    UNAUTHORIZED_ACCESS_ATTEMPT = "UNAUTHORIZED_ACCESS_ATTEMPT", "Unauthorized Access Attempt"


class ImmutableAuditQuerySet(models.QuerySet):
    def delete(self):
        raise PermissionDenied("AuditLog entries are immutable and cannot be deleted.")

    def update(self, **kwargs):
        raise PermissionDenied("AuditLog entries are immutable and cannot be modified.")


class AuditLog(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor_email = models.EmailField(db_index=True)
    actor_role = models.CharField(max_length=32, blank=True)
    action = models.CharField(max_length=40, choices=AuditAction.choices, db_index=True)
    target_type = models.CharField(max_length=64, blank=True)
    target_id = models.CharField(max_length=255, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    objects = ImmutableAuditQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Audit Log Entry"
        verbose_name_plural = "Audit Log Entries"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise PermissionDenied("AuditLog entries are append-only and cannot be modified.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionDenied("AuditLog entries are immutable and cannot be deleted.")

    def __str__(self) -> str:
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.actor_email} -> {self.action}"
