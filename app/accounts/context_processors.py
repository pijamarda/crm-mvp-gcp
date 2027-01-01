"""Template context processor exposing role permissions and dev switcher state."""

from __future__ import annotations

from django.conf import settings

from accounts.google_groups import is_google_groups_rbac_enabled
from accounts.roles import (
    DEMO_PERSONAS,
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_TREASURER,
    get_user_role,
)


def auth_context(request) -> dict:
    user = getattr(request, "user", None)
    role = get_user_role(user)
    dev_auth_enabled = bool(settings.DEBUG and getattr(settings, "AUTH_MODE", "iap") == "dev")
    return {
        "user_role": role,
        "is_admin_role": role == ROLE_ADMIN,
        "is_treasurer_role": role == ROLE_TREASURER,
        "can_reveal_iban": role in (ROLE_ADMIN, ROLE_TREASURER),
        "can_edit_crm": role in (ROLE_ADMIN, ROLE_COORDINATOR),
        "can_edit_billing": role in (ROLE_ADMIN, ROLE_TREASURER),
        "can_import_csv": role in (ROLE_ADMIN, ROLE_TREASURER),
        "can_view_audit": role in (ROLE_ADMIN, ROLE_TREASURER),
        "dev_auth_enabled": dev_auth_enabled,
        "demo_personas": DEMO_PERSONAS if dev_auth_enabled else [],
        "google_groups_rbac_enabled": is_google_groups_rbac_enabled(),
        "used_break_glass": bool(getattr(request, "used_break_glass", False)),
    }
