"""Read-only Audit Log views restricted to Admin and Treasurer roles."""

from __future__ import annotations

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from accounts.roles import ROLE_ADMIN, ROLE_TREASURER, role_required
from audit.models import AuditAction, AuditLog


@role_required(ROLE_ADMIN, ROLE_TREASURER)
def audit_list(request: HttpRequest) -> HttpResponse:
    qs = AuditLog.objects.all()
    action_filter = request.GET.get("action", "").strip()
    actor_filter = request.GET.get("actor", "").strip()

    if action_filter:
        qs = qs.filter(action=action_filter)
    if actor_filter:
        qs = qs.filter(actor_email__icontains=actor_filter)

    context = {
        "logs": qs[:200],
        "actions": AuditAction.choices,
        "selected_action": action_filter,
        "actor_query": actor_filter,
        "active_nav": "audit",
    }
    if request.headers.get("HX-Request"):
        return render(request, "audit/_audit_table.html", context)
    return render(request, "audit/audit_list.html", context)
