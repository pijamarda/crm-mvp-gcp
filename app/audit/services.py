"""Audit logging helper ensuring scrubbed metadata and request correlation."""

from __future__ import annotations

import ipaddress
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


def _parse_valid_ip(raw: str) -> str | None:
    candidate = (raw or "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _extract_client_ip(request) -> str | None:
    if not request:
        return None
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        # Walk right-to-left so client-prepended X-Forwarded-For values cannot spoof or corrupt the IP.
        parsed_ips = [
            ip
            for part in reversed(forwarded_for.split(","))
            if (ip := _parse_valid_ip(part)) is not None
        ]
        for ip in parsed_ips:
            if not ipaddress.ip_address(ip).is_private:
                return ip
        if parsed_ips:
            return parsed_ips[0]
    return _parse_valid_ip(request.META.get("REMOTE_ADDR", ""))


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

    raw_target_id = str(target_id)[:255] if target_id != "" else ""
    raw_target_type = str(target_type)[:64] if target_type else ""
    raw_request_id = (getattr(request, "request_id", "") if request else "")[:64]

    return AuditLog.objects.create(
        actor_email=(actor_email or "system@colegio-demo.es").lower(),
        actor_role=(actor_role or "System")[:32],
        action=action,
        target_type=raw_target_type,
        target_id=raw_target_id,
        metadata=_sanitize_value(metadata or {}),
        request_id=raw_request_id,
        ip_address=_extract_client_ip(request),
    )
