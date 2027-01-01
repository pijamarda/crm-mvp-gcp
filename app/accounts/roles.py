"""Role-based access control definitions and view decorators."""

from __future__ import annotations

from functools import wraps
from typing import Callable

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.http import HttpRequest, HttpResponse

ROLE_ADMIN = "Admin"
ROLE_TREASURER = "Treasurer"
ROLE_COORDINATOR = "Coordinator"
ROLE_VIEWER = "Viewer"

ALL_ROLES = (ROLE_ADMIN, ROLE_TREASURER, ROLE_COORDINATOR, ROLE_VIEWER)
ROLE_PRIORITY = {
    ROLE_ADMIN: 4,
    ROLE_TREASURER: 3,
    ROLE_COORDINATOR: 2,
    ROLE_VIEWER: 1,
}

DEMO_PERSONAS = [
    {
        "email": "admin@colegio-demo.es",
        "first_name": "Elena",
        "last_name": "Navarro",
        "role": ROLE_ADMIN,
        "label": "Admin (Full + Django Admin)",
    },
    {
        "email": "tesoreria@colegio-demo.es",
        "first_name": "Carlos",
        "last_name": "Mendoza",
        "role": ROLE_TREASURER,
        "label": "Treasurer (Billing + IBAN Reveal)",
    },
    {
        "email": "coordinacion@colegio-demo.es",
        "first_name": "Lucía",
        "last_name": "Herrera",
        "role": ROLE_COORDINATOR,
        "label": "Coordinator (Families & Activities)",
    },
    {
        "email": "lectura@colegio-demo.es",
        "first_name": "Javier",
        "last_name": "Ruiz",
        "role": ROLE_VIEWER,
        "label": "Viewer (Read-Only)",
    },
]
DEMO_PERSONA_BY_EMAIL = {p["email"]: p for p in DEMO_PERSONAS}


def ensure_role_groups() -> dict[str, Group]:
    groups = {}
    for role in ALL_ROLES:
        group, _ = Group.objects.get_or_create(name=role)
        groups[role] = group
    return groups


def get_user_role(user) -> str:
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    if getattr(user, "is_superuser", False):
        return ROLE_ADMIN
    names = list(user.groups.values_list("name", flat=True))
    best_role = ""
    best_score = 0
    for name in names:
        score = ROLE_PRIORITY.get(name, 0)
        if score > best_score:
            best_role = name
            best_score = score
    return best_role


def set_user_role(user, role: str) -> None:
    if role not in ROLE_PRIORITY:
        raise ValueError(f"Unknown role: {role}")
    groups = ensure_role_groups()
    user.groups.set([groups[role]])
    is_admin = role == ROLE_ADMIN
    if user.is_staff != is_admin or user.is_superuser != is_admin:
        user.is_staff = is_admin
        user.is_superuser = is_admin
        user.save(update_fields=["is_staff", "is_superuser"])


def clear_user_roles(user) -> None:
    """Strip all CRM role groups and Django Admin flags from a user."""
    user.groups.clear()
    if user.is_staff or user.is_superuser:
        user.is_staff = False
        user.is_superuser = False
        user.save(update_fields=["is_staff", "is_superuser"])


def sync_workspace_user_role(user, target_role: str) -> tuple[str, bool]:
    """Ensure ``user`` has exactly ``target_role`` (group + admin flags).

    Returns ``(previous_role, changed)``.
    """
    previous_role = get_user_role(user)
    expected_is_admin = target_role == ROLE_ADMIN
    current_group_names = set(user.groups.values_list("name", flat=True))
    needs_update = (
        previous_role != target_role
        or current_group_names != {target_role}
        or user.is_staff != expected_is_admin
        or user.is_superuser != expected_is_admin
    )
    if needs_update:
        set_user_role(user, target_role)
    return previous_role, previous_role != target_role


def get_or_provision_workspace_user(
    email: str,
    *,
    default_role: str = ROLE_VIEWER,
    first_name: str = "",
    last_name: str = "",
    initial_admin_emails: set[str] | None = None,
):
    User = get_user_model()
    normalized = email.strip().lower()
    user, created = User.objects.get_or_create(
        username=normalized,
        defaults={
            "email": normalized,
            "first_name": first_name or normalized.split("@")[0].replace(".", " ").title(),
            "last_name": last_name,
            "is_active": True,
            "is_staff": False,
            "is_superuser": False,
        },
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
        assigned_role = (
            ROLE_ADMIN
            if initial_admin_emails and normalized in initial_admin_emails
            else default_role
        )
        set_user_role(user, assigned_role)
    elif not user.groups.filter(name__in=ALL_ROLES).exists():
        assigned_role = (
            ROLE_ADMIN
            if initial_admin_emails and normalized in initial_admin_emails
            else default_role
        )
        set_user_role(user, assigned_role)
    return user


def user_has_role(user, *allowed_roles: str) -> bool:
    if not user or not getattr(user, "is_authenticated", False) or not getattr(user, "is_active", False):
        return False
    return get_user_role(user) in allowed_roles


def role_required(*allowed_roles: str) -> Callable:
    """Enforce allowed CRM roles and log unauthorized access attempts to the audit log."""

    def decorator(view_func: Callable) -> Callable:
        @wraps(view_func)
        def _wrapped(request: HttpRequest, *args, **kwargs) -> HttpResponse:
            if not getattr(request, "user", None) or not request.user.is_authenticated:
                return HttpResponse("Authentication required.", status=401)
            if not user_has_role(request.user, *allowed_roles):
                from audit.models import AuditAction
                from audit.services import record_audit_event

                record_audit_event(
                    AuditAction.UNAUTHORIZED_ACCESS_ATTEMPT,
                    request=request,
                    target_type="view",
                    target_id=request.path,
                    metadata={
                        "required_roles": list(allowed_roles),
                        "method": request.method,
                    },
                )
                return HttpResponse(
                    "Forbidden: your Workspace role does not permit this action.",
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return _wrapped

    return decorator
