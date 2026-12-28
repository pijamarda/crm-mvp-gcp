"""Tests for immutable append-only AuditLog and role-restricted UI/Admin."""

from __future__ import annotations

import pytest
from django.contrib.admin.sites import AdminSite
from django.core.exceptions import PermissionDenied
from django.test import RequestFactory, override_settings
from django.urls import reverse

from audit.admin import AuditLogAdmin
from audit.models import AuditAction, AuditLog
from audit.services import record_audit_event

pytestmark = pytest.mark.django_db


def test_audit_log_immutability_and_scrubbing():
    entry = record_audit_event(
        AuditAction.IBAN_REVEALED,
        actor_email="tesoreria@colegio-demo.es",
        actor_role="Treasurer",
        target_type="sepa_mandate",
        target_id="42",
        metadata={"note": "checked ES1599990000000000001001"},
    )
    assert "ES1599990000000000001001" not in str(entry.metadata)
    assert "REDACTED" in str(entry.metadata)

    # Updating an existing entry must fail
    entry.actor_role = "Tampered"
    with pytest.raises(PermissionDenied):
        entry.save()

    # Deleting an entry must fail
    with pytest.raises(PermissionDenied):
        entry.delete()

    # Bulk update/delete on queryset must fail
    with pytest.raises(PermissionDenied):
        AuditLog.objects.filter(pk=entry.pk).update(actor_role="Tampered")
    with pytest.raises(PermissionDenied):
        AuditLog.objects.filter(pk=entry.pk).delete()


def test_audit_admin_strictly_readonly():
    admin_obj = AuditLogAdmin(AuditLog, AdminSite())
    req = RequestFactory().get("/admin/audit/auditlog/")
    assert admin_obj.has_add_permission(req) is False
    assert admin_obj.has_change_permission(req) is False
    assert admin_obj.has_delete_permission(req) is False


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_audit_ui_role_enforcement(client):
    record_audit_event(AuditAction.CSV_IMPORT, actor_email="admin@colegio-demo.es", actor_role="Admin")

    client.post(reverse("accounts:dev_switch_persona"), {"email": "coordinacion@colegio-demo.es"})
    assert client.get(reverse("audit:list")).status_code == 403

    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})
    resp = client.get(reverse("audit:list"))
    assert resp.status_code == 200
    assert b"CSV_IMPORT" in resp.content
