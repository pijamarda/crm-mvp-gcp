"""Security middleware, IBAN-redacting log filter, and liveness health check."""

from __future__ import annotations

import logging
import re
import uuid

from django.http import HttpRequest, HttpResponse, JsonResponse

# Matches European IBAN patterns with or without whitespace (e.g., ES91 2100 0418 4502 0005 1332)
IBAN_PATTERN = re.compile(r"\b[A-Z]{2}\d{2}(?:[\s-]?[A-Z0-9]{4}){2,7}(?:[\s-]?[A-Z0-9]{1,4})?\b")


def scrub_iban_text(value: str) -> str:
    """Redact any IBAN-like substring from text before logging."""
    def _mask(match: re.Match[str]) -> str:
        raw = re.sub(r"[\s-]+", "", match.group(0))
        if len(raw) < 15:
            return match.group(0)
        return f"{raw[:2]}**REDACTED**{raw[-4:]}"

    return IBAN_PATTERN.sub(_mask, value)


class IBANRedactingFilter(logging.Filter):
    """Logging filter preventing plaintext IBANs from ever appearing in logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = scrub_iban_text(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    scrub_iban_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: scrub_iban_text(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


_SAFE_TRACE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class RequestIDMiddleware:
    """Attach a correlation ID to every request and response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        cloud_trace = request.META.get("HTTP_X_CLOUD_TRACE_CONTEXT", "")
        candidate = cloud_trace.split("/")[0].strip() if cloud_trace else ""
        request_id = candidate if _SAFE_TRACE_ID_RE.match(candidate) else str(uuid.uuid4())
        request.request_id = request_id
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        return response


class ContentSecurityPolicyMiddleware:
    """Apply strict security headers (CSP, Referrer-Policy, Permissions-Policy)."""

    CSP_VALUE = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "font-src 'self'; "
        "connect-src 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        # Keep Django Admin functional while still enforcing strict defaults on CRM pages
        if not request.path.startswith("/admin/"):
            response.setdefault("Content-Security-Policy", self.CSP_VALUE)
        response.setdefault("Referrer-Policy", "same-origin")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response


def healthz(request: HttpRequest) -> JsonResponse:
    """Unauthenticated liveness endpoint for Cloud Run probes (no PII or internals)."""
    return JsonResponse({"status": "ok"}, status=200)
