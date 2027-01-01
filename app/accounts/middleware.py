"""Google Cloud Run Direct IAP JWT verification & local dev auth middleware."""

from __future__ import annotations

import logging
import threading

from django.conf import settings
from django.contrib.auth import get_user_model
from django.http import HttpRequest, HttpResponse
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token

from accounts.google_groups import (
    GoogleGroupsSyncError,
    is_google_groups_rbac_enabled,
    resolve_role_from_google_groups,
)
from accounts.roles import (
    DEMO_PERSONA_BY_EMAIL,
    ROLE_ADMIN,
    ROLE_VIEWER,
    clear_user_roles,
    get_or_provision_workspace_user,
    get_user_role,
    set_user_role,
    sync_workspace_user_role,
)

logger = logging.getLogger(__name__)

EXEMPT_PATHS = ("/healthz", "/healthz/")
_thread_local = threading.local()
_IAP_CERTS_HTTP_TIMEOUT_SECONDS = 5


class _BoundedGoogleRequest(google_requests.Request):
    """Thread-local HTTP transport for IAP JWK fetches with an explicit network timeout."""

    def __call__(self, url, method="GET", body=None, headers=None, timeout=None, **kwargs):
        return super().__call__(
            url,
            method=method,
            body=body,
            headers=headers,
            timeout=_IAP_CERTS_HTTP_TIMEOUT_SECONDS if timeout is None else timeout,
            **kwargs,
        )


def _get_iap_http_request() -> google_requests.Request:
    req = getattr(_thread_local, "iap_http_request", None)
    if req is None:
        req = _BoundedGoogleRequest()
        _thread_local.iap_http_request = req
    return req


def verify_iap_jwt_assertion(assertion: str) -> dict:
    """Cryptographically verify the signed X-Goog-IAP-JWT-Assertion JWT."""
    claims = id_token.verify_token(
        assertion,
        _get_iap_http_request(),
        audience=settings.IAP_EXPECTED_AUDIENCE,
        certs_url=settings.IAP_CERTS_URL,
    )
    if claims.get("iss") != settings.IAP_ISSUER:
        raise ValueError("Unexpected IAP JWT issuer.")
    email = (claims.get("email") or "").strip().lower()
    if not email or "@" not in email:
        raise ValueError("IAP JWT missing valid email claim.")
    return claims


def is_allowed_workspace_email(email: str) -> bool:
    allowed_domain = getattr(settings, "ALLOWED_WORKSPACE_DOMAIN", "").strip().lower()
    if not allowed_domain:
        return False
    parts = email.strip().lower().rsplit("@", 1)
    return len(parts) == 2 and parts[1] == allowed_domain


class WorkspaceIAPAuthMiddleware:
    """Authenticates every non-health request via Cloud Run Direct IAP or local-only dev switcher."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        path = request.path
        if path in EXEMPT_PATHS or path.startswith("/static/"):
            return self.get_response(request)

        auth_mode = getattr(settings, "AUTH_MODE", "iap").lower()

        if auth_mode == "dev":
            if not settings.DEBUG:
                logger.error("Blocked AUTH_MODE=dev while DEBUG=False.")
                return HttpResponse("Server authentication misconfiguration.", status=500)
            user = self._authenticate_dev_persona(request)
        else:
            result = self._authenticate_iap(request)
            if isinstance(result, HttpResponse):
                return result
            user = result

        request.user = user
        request._cached_user = user

        # Enforce strict Admin-only access to Django Admin
        if path.startswith("/admin/") and get_user_role(user) != ROLE_ADMIN:
            from audit.models import AuditAction
            from audit.services import record_audit_event

            record_audit_event(
                AuditAction.UNAUTHORIZED_ACCESS_ATTEMPT,
                request=request,
                target_type="django_admin",
                target_id=path,
                metadata={"method": request.method},
            )
            return HttpResponse("Forbidden: Django Admin requires the Admin role.", status=403)

        return self.get_response(request)

    def _authenticate_iap(self, request: HttpRequest):
        assertion = request.META.get("HTTP_X_GOOG_IAP_JWT_ASSERTION", "").strip()
        if not assertion:
            # Never trust unsigned headers like X-Goog-Authenticated-User-Email
            return HttpResponse("Unauthorized: missing X-Goog-IAP-JWT-Assertion header.", status=401)

        try:
            claims = verify_iap_jwt_assertion(assertion)
        except Exception as exc:
            logger.warning("Rejected invalid IAP JWT assertion: %s", exc)
            return HttpResponse("Forbidden: invalid or expired IAP assertion.", status=403)

        email = claims["email"].strip().lower()
        if not is_allowed_workspace_email(email):
            logger.warning("Rejected IAP user outside Workspace domain: %s", email)
            return HttpResponse("Forbidden: email domain is not allowed.", status=403)

        request.used_break_glass = False

        if is_google_groups_rbac_enabled():
            return self._authenticate_iap_via_google_groups(request, email)

        user = get_or_provision_workspace_user(
            email,
            default_role=ROLE_VIEWER,
            initial_admin_emails=getattr(settings, "INITIAL_ADMIN_EMAILS", set()),
        )
        if not user.is_active:
            return HttpResponse("Forbidden: account is disabled.", status=403)
        return user

    def _authenticate_iap_via_google_groups(self, request: HttpRequest, email: str):
        break_glass_emails = {
            e.strip().lower()
            for e in getattr(settings, "BREAK_GLASS_ADMIN_EMAILS", set())
            if e and e.strip()
        }
        is_break_glass = email in break_glass_emails
        used_break_glass = False
        sync_error_reason = ""

        try:
            resolved_role = resolve_role_from_google_groups(email)
        except GoogleGroupsSyncError as exc:
            if is_break_glass:
                logger.warning(
                    "Break-glass admin %s granted Admin access while Google Groups sync failed: %s",
                    email,
                    exc,
                )
                resolved_role = ROLE_ADMIN
                used_break_glass = True
                sync_error_reason = "google_groups_api_unavailable"
            else:
                logger.error("Blocking %s because Google Groups RBAC sync failed: %s", email, exc)
                return HttpResponse(
                    "Service Unavailable: unable to verify Google Group permissions.",
                    status=503,
                )

        if resolved_role is None:
            if is_break_glass:
                logger.warning(
                    "Break-glass admin %s granted Admin access (not in any configured CRM Google Group).",
                    email,
                )
                resolved_role = ROLE_ADMIN
                used_break_glass = True
                sync_error_reason = "not_in_role_groups"
            else:
                User = get_user_model()
                existing_user = User.objects.filter(username=email).first()
                if existing_user is not None:
                    clear_user_roles(existing_user)
                from audit.models import AuditAction
                from audit.services import record_audit_event

                record_audit_event(
                    AuditAction.UNAUTHORIZED_ACCESS_ATTEMPT,
                    request=request,
                    actor_email=email,
                    actor_role="Unassigned",
                    target_type="google_groups_rbac",
                    target_id=request.path,
                    metadata={"reason": "not_in_any_crm_google_group", "method": request.method},
                )
                return HttpResponse(
                    "Forbidden: your Workspace account is not assigned to any authorized CRM Google Group.",
                    status=403,
                )

        user = get_or_provision_workspace_user(
            email,
            default_role=resolved_role,
            initial_admin_emails=set(),
        )
        if not user.is_active:
            return HttpResponse("Forbidden: account is disabled.", status=403)

        previous_role, changed = sync_workspace_user_role(user, resolved_role)
        request.used_break_glass = used_break_glass
        if changed:
            from audit.models import AuditAction
            from audit.services import record_audit_event

            metadata = {
                "previous_role": previous_role or "None",
                "new_role": resolved_role,
                "source": "break_glass" if used_break_glass else "google_groups",
            }
            if sync_error_reason:
                metadata["break_glass_reason"] = sync_error_reason

            record_audit_event(
                AuditAction.ROLE_CHANGED,
                request=request,
                actor_email=email,
                actor_role=resolved_role,
                target_type="user",
                target_id=email,
                metadata=metadata,
            )
        return user

    def _authenticate_dev_persona(self, request: HttpRequest):
        default_email = "admin@colegio-demo.es"
        selected_email = request.session.get("dev_persona_email", default_email)
        persona = DEMO_PERSONA_BY_EMAIL.get(selected_email) or DEMO_PERSONA_BY_EMAIL[default_email]

        user = get_or_provision_workspace_user(
            persona["email"],
            default_role=persona["role"],
            first_name=persona["first_name"],
            last_name=persona["last_name"],
        )
        if get_user_role(user) != persona["role"]:
            set_user_role(user, persona["role"])
        return user
