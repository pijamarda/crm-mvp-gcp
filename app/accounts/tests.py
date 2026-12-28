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

from accounts.middleware import verify_iap_jwt_assertion
from accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_TREASURER, ROLE_VIEWER, get_user_role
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
