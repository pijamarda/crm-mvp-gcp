"""Audit logging helper ensuring scrubbed metadata and request correlation."""

from __future__ import annotations

from typing import Any

from accounts.roles import get_user_role
from audit.models import AuditLog
from config.security import scrub_iban_text


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, str):
        return scrub_iban_text(value)
    if isinstance(value, dict):
        return {k: _sanitize_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize_value(v) for v in value]
    return value


def _extract_client_ip(request) -> str | None:
    if not request:
        return None
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip() or None
    return request.META.get("REMOTE_ADDR") or None


def record_audit_event(
    action: str,
    *,
    request=None,
    actor_email: str = "",
    actor_role: str = "",
    target_type: str = "",
    target_id: str | int = "",
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    if request is not None and getattr(request, "user", None) and request.user.is_authenticated:
        actor_email = actor_email or request.user.email or request.user.username
        actor_role = actor_role or get_user_role(request.user)

    return AuditLog.objects.create(
        actor_email=(actor_email or "system@colegio-demo.es").lower(),
        actor_role=actor_role or "System",
        action=action,
        target_type=target_type,
        target_id=str(target_id) if target_id != "" else "",
        metadata=_sanitize_value(metadata or {}),
        request_id=getattr(request, "request_id", "") if request else "",
        ip_address=_extract_client_ip(request),
    )
