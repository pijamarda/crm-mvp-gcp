"""Tests for Cloud Run Direct IAP JWT auth, Workspace domain check, RBAC, and security hardening."""

from __future__ import annotations

import logging
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.exceptions import ImproperlyConfigured
from django.test import override_settings
from django.urls import reverse

from accounts.google_groups import (
    GoogleGroupsSyncError,
    clear_google_groups_cache,
    resolve_role_from_google_groups,
)
from accounts.middleware import verify_iap_jwt_assertion
from accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_TREASURER, ROLE_VIEWER, get_user_role
from audit.models import AuditAction, AuditLog
from config.security import IBANRedactingFilter
from config.settings import validate_runtime_security_config

pytestmark = pytest.mark.django_db


def test_verify_iap_jwt_assertion_with_real_es256_jwk_set():
    import json
    import time
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec

    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = "iap-test-key-1"
    jwk_dict["alg"] = "ES256"
    jwk_dict["use"] = "sig"
    jwk_set = {"keys": [jwk_dict]}

    aud = "/projects/123456789012/locations/europe-southwest1/services/school-crm"
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": "https://cloud.google.com/iap",
            "aud": aud,
            "email": "admin@school.org",
            "sub": "accounts.google.com:12345",
            "iat": now,
            "exp": now + 300,
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "iap-test-key-1"},
    )

    with override_settings(
        IAP_EXPECTED_AUDIENCE=aud,
        IAP_CERTS_URL="https://www.gstatic.com/iap/verify/public_key-jwk",
    ):
        with patch("google.oauth2.id_token._fetch_certs", return_value=jwk_set):
            claims = verify_iap_jwt_assertion(token)
            assert claims["email"] == "admin@school.org"
            assert claims["aud"] == aud


def test_fail_closed_when_dev_mode_and_debug_false():
    key = Fernet.generate_key().decode()
    with pytest.raises(ImproperlyConfigured, match="AUTH_MODE=dev is strictly forbidden"):
        validate_runtime_security_config(
            debug=False,
            auth_mode="dev",
            secret_key="real-prod-secret",
            encryption_keys_raw=key,
            iap_audience="/projects/123/locations/eu/services/crm",
            allowed_workspace_domain="colegio-demo.es",
        )


def test_fail_closed_when_encryption_key_missing():
    with pytest.raises(ImproperlyConfigured, match="FIELD_ENCRYPTION_KEYS"):
        validate_runtime_security_config(
            debug=True,
            auth_mode="dev",
            secret_key="dev-secret",
            encryption_keys_raw="",
            iap_audience="",
            allowed_workspace_domain="colegio-demo.es",
        )


def test_fail_closed_when_sample_dev_fernet_key_used_in_production():
    with pytest.raises(ImproperlyConfigured, match="sample development FIELD_ENCRYPTION_KEYS"):
        validate_runtime_security_config(
            debug=False,
            auth_mode="iap",
            secret_key="real-prod-secret",
            encryption_keys_raw="v1b7r9S8Y0b5H6t9K2m4P6q8R0u2W4y6Z8a0C2e4G6I=",
            iap_audience="/projects/123/locations/eu/services/crm",
            allowed_workspace_domain="colegio-demo.es",
        )


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="colegio-demo.es",
)
def test_healthz_accessible_without_iap_headers(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="colegio-demo.es",
)
def test_iap_missing_header_and_spoofed_email_rejected_401(client):
    resp = client.get("/")
    assert resp.status_code == 401

    # Unsigned email header alone must NEVER authenticate a request
    spoof = client.get("/", HTTP_X_GOOG_AUTHENTICATED_USER_EMAIL="accounts.google.com:admin@colegio-demo.es")
    assert spoof.status_code == 401


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="colegio-demo.es",
)
@patch("accounts.middleware.verify_iap_jwt_assertion", side_effect=ValueError("Token expired"))
def test_iap_invalid_or_expired_jwt_rejected_403(mock_verify, client):
    resp = client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="bad.jwt.token")
    assert resp.status_code == 403
    mock_verify.assert_called_once()


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="colegio-demo.es",
)
@patch(
    "accounts.middleware.verify_iap_jwt_assertion",
    return_value={"iss": "https://cloud.google.com/iap", "email": "intruder@gmail.com"},
)
def test_iap_disallowed_domain_rejected_403(mock_verify, client):
    resp = client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="valid.external.jwt")
    assert resp.status_code == 403


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="colegio-demo.es",
    INITIAL_ADMIN_EMAILS={"boss@colegio-demo.es"},
)
def test_iap_valid_jwt_provisions_least_privilege_viewer_and_initial_admin(client):
    User = get_user_model()
    with patch(
        "accounts.middleware.verify_iap_jwt_assertion",
        return_value={"iss": "https://cloud.google.com/iap", "email": "newstaff@colegio-demo.es"},
    ):
        resp = client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="valid.jwt")
        assert resp.status_code == 200
        user = User.objects.get(email="newstaff@colegio-demo.es")
        assert get_user_role(user) == ROLE_VIEWER
        assert user.is_staff is False
        # Viewer cannot open Django Admin
        admin_resp = client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="valid.jwt")
        assert admin_resp.status_code == 403

    with patch(
        "accounts.middleware.verify_iap_jwt_assertion",
        return_value={"iss": "https://cloud.google.com/iap", "email": "boss@colegio-demo.es"},
    ):
        admin_resp = client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="valid.admin.jwt")
        assert admin_resp.status_code == 200
        boss = User.objects.get(email="boss@colegio-demo.es")
        assert get_user_role(boss) == ROLE_ADMIN
        assert boss.is_staff is True


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_dev_persona_switcher_and_role_boundaries(client):
    # Switch to Viewer -> read-only
    client.post(reverse("accounts:dev_switch_persona"), {"email": "lectura@colegio-demo.es"})
    assert client.get("/").status_code == 200
    assert client.get(reverse("crm:family_create")).status_code == 403
    assert client.get(reverse("audit:list")).status_code == 403
    assert client.get("/admin/").status_code == 403

    # Switch to Coordinator -> can open family create, blocked from audit & admin
    client.post(reverse("accounts:dev_switch_persona"), {"email": "coordinacion@colegio-demo.es"})
    assert client.get(reverse("crm:family_create")).status_code == 200
    assert client.get(reverse("audit:list")).status_code == 403
    assert client.get("/admin/").status_code == 403

    # Switch to Treasurer -> can open audit & billing, blocked from admin
    client.post(reverse("accounts:dev_switch_persona"), {"email": "tesoreria@colegio-demo.es"})
    assert client.get(reverse("audit:list")).status_code == 200
    assert client.get(reverse("crm:csv_import")).status_code == 200
    assert client.get("/admin/").status_code == 403

    # Switch to Admin -> full access including /admin/
    client.post(reverse("accounts:dev_switch_persona"), {"email": "admin@colegio-demo.es"})
    assert client.get("/admin/").status_code == 200
    assert client.get(reverse("audit:list")).status_code == 200


@override_settings(AUTH_MODE="dev", DEBUG=True)
def test_security_headers_and_iban_log_redaction(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "default-src 'self'" in resp["Content-Security-Policy"]
    assert resp["X-Frame-Options"] == "DENY"
    assert resp["Referrer-Policy"] == "same-origin"
    assert "X-Request-ID" in resp

    flt = IBANRedactingFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Processing mandate %s for account ES15 9999 0000 0000 0000 1001",
        args=("ES8599990000000000001002",),
        exc_info=None,
    )
    assert flt.filter(record) is True
    formatted = record.getMessage()
    assert "ES1599990000000000001001" not in formatted
    assert "ES15 9999 0000 0000 0000 1001" not in formatted
    assert "ES8599990000000000001002" not in formatted
    assert "REDACTED" in formatted


def test_fail_closed_when_google_groups_rbac_enabled_without_groups():
    key = Fernet.generate_key().decode()
    with pytest.raises(ImproperlyConfigured, match="GOOGLE_GROUPS_RBAC_ENABLED=True"):
        validate_runtime_security_config(
            debug=False,
            auth_mode="iap",
            secret_key="real-prod-secret",
            encryption_keys_raw=key,
            iap_audience="/projects/123/locations/eu/services/crm",
            allowed_workspace_domain="school.org",
            google_groups_rbac_enabled=True,
            google_role_groups={"Admin": "", "Treasurer": "", "Coordinator": "", "Viewer": ""},
        )


@override_settings(
    GOOGLE_GROUPS_RBAC_ENABLED=True,
    GOOGLE_GROUPS_CACHE_TTL_SECONDS=60,
    GOOGLE_ROLE_GROUPS={
        ROLE_ADMIN: "crm-admins@school.org",
        ROLE_TREASURER: "crm-treasurers@school.org",
        ROLE_COORDINATOR: "crm-coordinators@school.org",
        ROLE_VIEWER: "crm-viewers@school.org",
    },
)
def test_cloud_identity_client_resolves_paginated_nested_groups_and_caches():
    clear_google_groups_cache()
    call_count = {"get": 0}

    class FakeResponse:
        def __init__(self, status_code: int, payload: dict):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    class FakeSession:
        def get(self, url, params=None, timeout=5):
            call_count["get"] += 1
            params = params or {}
            if url.endswith("/groups:lookup"):
                group_id_map = {
                    "crm-admins@school.org": "groups/g-admin",
                    "crm-treasurers@school.org": "groups/g-treas",
                    "crm-coordinators@school.org": "groups/g-coord",
                    "crm-viewers@school.org": "groups/g-view",
                    "sub-coordinators@school.org": "groups/g-subcoord",
                }
                gid = group_id_map[params["groupKey.id"]]
                return FakeResponse(200, {"name": gid})

            if url.endswith("/groups/g-admin/memberships"):
                return FakeResponse(
                    200,
                    {"memberships": [{"preferredMemberKey": {"id": "admin@school.org"}, "type": "USER"}]},
                )
            if url.endswith("/groups/g-treas/memberships"):
                if not params.get("pageToken"):
                    return FakeResponse(
                        200,
                        {
                            "memberships": [{"preferredMemberKey": {"id": "dual@school.org"}, "type": "USER"}],
                            "nextPageToken": "page-2",
                        },
                    )
                return FakeResponse(
                    200,
                    {"memberships": [{"preferredMemberKey": {"id": "teso@school.org"}, "type": "USER"}]},
                )
            if url.endswith("/groups/g-coord/memberships"):
                return FakeResponse(
                    200,
                    {
                        "memberships": [
                            {"preferredMemberKey": {"id": "dual@school.org"}, "type": "USER"},
                            {"preferredMemberKey": {"id": "sub-coordinators@school.org"}, "type": "GROUP"},
                        ]
                    },
                )
            if url.endswith("/groups/g-subcoord/memberships"):
                return FakeResponse(
                    200,
                    {
                        "memberships": [
                            {"preferredMemberKey": {"id": "nested@school.org"}, "type": "USER"},
                            # Cycle back to parent group must be ignored safely
                            {"preferredMemberKey": {"id": "crm-coordinators@school.org"}, "type": "GROUP"},
                        ]
                    },
                )
            if url.endswith("/groups/g-view/memberships"):
                return FakeResponse(
                    200,
                    {"memberships": [{"preferredMemberKey": {"id": "viewer@school.org"}, "type": "USER"}]},
                )
            return FakeResponse(404, {"error": "not found"})

    with patch("accounts.google_groups._get_authorized_session", return_value=FakeSession()):
        assert resolve_role_from_google_groups("admin@school.org") == ROLE_ADMIN
        # Dual member (Treasurer + Coordinator) gets highest privilege: Treasurer
        assert resolve_role_from_google_groups("dual@school.org") == ROLE_TREASURER
        # Nested subgroup member resolved without Enterprise transitive API
        assert resolve_role_from_google_groups("nested@school.org") == ROLE_COORDINATOR
        assert resolve_role_from_google_groups("viewer@school.org") == ROLE_VIEWER
        assert resolve_role_from_google_groups("nobody@school.org") is None

        first_pass_calls = call_count["get"]
        # Subsequent lookups must hit TTL cache (zero extra HTTP calls)
        assert resolve_role_from_google_groups("nested@school.org") == ROLE_COORDINATOR
        assert call_count["get"] == first_pass_calls

    clear_google_groups_cache()


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="school.org",
    GOOGLE_GROUPS_RBAC_ENABLED=True,
    BREAK_GLASS_ADMIN_EMAILS={"breakglass@school.org"},
    GOOGLE_ROLE_GROUPS={
        ROLE_ADMIN: "crm-admins@school.org",
        ROLE_TREASURER: "crm-treasurers@school.org",
        ROLE_COORDINATOR: "crm-coordinators@school.org",
        ROLE_VIEWER: "crm-viewers@school.org",
    },
)
def test_google_groups_rbac_sync_promotion_demotion_removal_and_break_glass(client):
    User = get_user_model()
    clear_google_groups_cache()

    # 1. Coordinator logs in -> synced automatically, blocked from /admin/
    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "maria@school.org"},
        ),
        patch("accounts.middleware.resolve_role_from_google_groups", return_value=ROLE_COORDINATOR),
    ):
        assert client.get(reverse("crm:family_create"), HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 200
        assert client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 403
        maria = User.objects.get(email="maria@school.org")
        assert get_user_role(maria) == ROLE_COORDINATOR
        assert maria.is_staff is False

    # 2. Promoted to Admin in Google Groups -> automatically promoted + ROLE_CHANGED audited
    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "maria@school.org"},
        ),
        patch("accounts.middleware.resolve_role_from_google_groups", return_value=ROLE_ADMIN),
    ):
        assert client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 200
        maria.refresh_from_db()
        assert get_user_role(maria) == ROLE_ADMIN
        assert maria.is_staff is True
        assert maria.is_superuser is True
        assert AuditLog.objects.filter(
            action=AuditAction.ROLE_CHANGED,
            target_id="maria@school.org",
        ).exists()

    # 3. Removed from all CRM Google Groups -> 403 Forbidden + privileges stripped
    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "maria@school.org"},
        ),
        patch("accounts.middleware.resolve_role_from_google_groups", return_value=None),
    ):
        assert client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 403
        maria.refresh_from_db()
        assert get_user_role(maria) == ""
        assert maria.is_staff is False
        assert maria.is_superuser is False

    # 4. Cloud Identity API outage -> regular user gets 503 (fail-closed), break-glass admin gets 200 + banner
    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "maria@school.org"},
        ),
        patch(
            "accounts.middleware.resolve_role_from_google_groups",
            side_effect=GoogleGroupsSyncError("Cloud Identity API 500"),
        ),
    ):
        assert client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 503

    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "breakglass@school.org"},
        ),
        patch(
            "accounts.middleware.resolve_role_from_google_groups",
            side_effect=GoogleGroupsSyncError("Cloud Identity API 500"),
        ),
    ):
        resp = client.get("/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt")
        assert resp.status_code == 200
        assert b"BREAK-GLASS ADMIN" in resp.content
        assert client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 200


@override_settings(
    AUTH_MODE="iap",
    DEBUG=False,
    SECURE_SSL_REDIRECT=False,
    IAP_EXPECTED_AUDIENCE="/projects/123456/locations/europe-southwest1/services/school-crm",
    ALLOWED_WORKSPACE_DOMAIN="school.org",
    GOOGLE_GROUPS_RBAC_ENABLED=True,
    GOOGLE_ROLE_GROUPS={
        ROLE_ADMIN: "crm-admins@school.org",
        ROLE_TREASURER: "crm-treasurers@school.org",
        ROLE_COORDINATOR: "crm-coordinators@school.org",
        ROLE_VIEWER: "crm-viewers@school.org",
    },
)
def test_django_admin_locks_user_roles_and_groups_when_google_groups_enabled(client):
    from django.contrib import admin as django_admin
    from django.contrib.auth.models import Group
    from django.test import RequestFactory

    User = get_user_model()
    with (
        patch(
            "accounts.middleware.verify_iap_jwt_assertion",
            return_value={"iss": "https://cloud.google.com/iap", "email": "admin@school.org"},
        ),
        patch("accounts.middleware.resolve_role_from_google_groups", return_value=ROLE_ADMIN),
    ):
        assert client.get("/admin/", HTTP_X_GOOG_IAP_JWT_ASSERTION="jwt").status_code == 200

    admin_user = User.objects.get(email="admin@school.org")
    rf = RequestFactory()
    req = rf.get("/admin/")
    req.user = admin_user

    group_admin = django_admin.site._registry[Group]
    assert group_admin.has_add_permission(req) is False
    assert group_admin.has_change_permission(req) is False
    assert group_admin.has_delete_permission(req) is False

    user_admin = django_admin.site._registry[User]
    assert user_admin.has_add_permission(req) is False
    readonly = user_admin.get_readonly_fields(req, admin_user)
    for field in ("groups", "user_permissions", "is_staff", "is_superuser"):
        assert field in readonly
