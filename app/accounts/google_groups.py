"""Cloud Identity Google Groups RBAC resolver with TTL caching and nested group support.

Uses standard Cloud Identity Groups API v1 endpoints (``groups.lookup`` and
``groups.memberships.list`` with ``view=FULL``), which work across ALL Google
Workspace and Cloud Identity editions—including Cloud Identity Free and Business
Starter—without requiring Enterprise-only transitive search endpoints or
Domain-Wide Delegation JSON keys.

On Cloud Run, Application Default Credentials authenticate as the attached
runtime Service Account, which only needs the built-in Workspace **Groups Reader**
admin role assigned in Google Admin Console.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

import google.auth
from django.conf import settings
from google.auth.transport.requests import AuthorizedSession

from accounts.roles import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_TREASURER, ROLE_VIEWER

logger = logging.getLogger(__name__)

CLOUD_IDENTITY_BASE_URL = "https://cloudidentity.googleapis.com/v1"
CLOUD_IDENTITY_GROUPS_READONLY_SCOPE = "https://www.googleapis.com/auth/cloud-identity.groups.readonly"
DEFAULT_HTTP_TIMEOUT_SECONDS = 5
MAX_NESTED_GROUP_DEPTH = 5

ROLE_RESOLUTION_ORDER = (
    ROLE_ADMIN,
    ROLE_TREASURER,
    ROLE_COORDINATOR,
    ROLE_VIEWER,
)


class GoogleGroupsSyncError(RuntimeError):
    """Raised when Google Group memberships cannot be fetched from Cloud Identity API."""


_cache_lock = threading.Lock()
_group_name_cache: dict[str, str] = {}
_role_members_cache: tuple[float, dict[str, frozenset[str]]] | None = None
_authorized_session: AuthorizedSession | None = None


def clear_google_groups_cache() -> None:
    """Clear all cached group IDs, memberships, and HTTP session (used in tests)."""
    global _role_members_cache, _authorized_session
    with _cache_lock:
        _group_name_cache.clear()
        _role_members_cache = None
        _authorized_session = None


def get_configured_role_groups() -> dict[str, str]:
    """Return configured non-empty role -> Google Group email mappings."""
    configured = getattr(settings, "GOOGLE_ROLE_GROUPS", {}) or {}
    return {
        role: email.strip().lower()
        for role in ROLE_RESOLUTION_ORDER
        if (email := (configured.get(role) or "").strip().lower())
    }


def is_google_groups_rbac_enabled() -> bool:
    return bool(getattr(settings, "GOOGLE_GROUPS_RBAC_ENABLED", False))


def _get_authorized_session() -> AuthorizedSession:
    """Create a fresh AuthorizedSession per cache refresh so Gunicorn threads never share a mutable Session."""
    try:
        credentials, _ = google.auth.default(scopes=[CLOUD_IDENTITY_GROUPS_READONLY_SCOPE])
        return AuthorizedSession(credentials)
    except Exception as exc:
        raise GoogleGroupsSyncError(
            f"Failed to acquire Google Cloud ADC credentials for Cloud Identity API: {exc}"
        ) from exc


def _http_get_json(session: AuthorizedSession, url: str, params: dict[str, Any]) -> dict[str, Any]:
    try:
        response = session.get(url, params=params, timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)
    except Exception as exc:
        raise GoogleGroupsSyncError(f"Cloud Identity API request failed for {url}: {exc}") from exc

    if response.status_code != 200:
        detail = response.text[:300]
        raise GoogleGroupsSyncError(
            f"Cloud Identity API returned HTTP {response.status_code} for {url}: {detail}"
        )

    try:
        return response.json()
    except ValueError as exc:
        raise GoogleGroupsSyncError(f"Invalid JSON from Cloud Identity API for {url}") from exc


def _lookup_group_resource_name(session: AuthorizedSession, group_email: str) -> str:
    cached = _group_name_cache.get(group_email)
    if cached:
        return cached

    payload = _http_get_json(
        session,
        f"{CLOUD_IDENTITY_BASE_URL}/groups:lookup",
        params={"groupKey.id": group_email},
    )
    name = (payload.get("name") or "").strip()
    if not name:
        raise GoogleGroupsSyncError(
            f"Cloud Identity groups:lookup returned no resource name for '{group_email}'."
        )
    _group_name_cache[group_email] = name
    return name


def _list_group_member_emails(
    session: AuthorizedSession,
    group_email: str,
    *,
    visited_groups: set[str] | None = None,
    depth: int = 0,
) -> set[str]:
    visited = visited_groups if visited_groups is not None else set()
    normalized_group = group_email.strip().lower()
    if normalized_group in visited or depth > MAX_NESTED_GROUP_DEPTH:
        return set()
    visited.add(normalized_group)

    group_resource_name = _lookup_group_resource_name(session, normalized_group)
    members: set[str] = set()
    page_token = ""

    while True:
        params: dict[str, Any] = {"view": "FULL", "pageSize": 200}
        if page_token:
            params["pageToken"] = page_token

        try:
            payload = _http_get_json(
                session,
                f"{CLOUD_IDENTITY_BASE_URL}/{group_resource_name}/memberships",
                params=params,
            )
        except GoogleGroupsSyncError as exc:
            # If the cached group ID went stale (e.g., group recreated), retry lookup once.
            if "HTTP 404" in str(exc) and normalized_group in _group_name_cache:
                _group_name_cache.pop(normalized_group, None)
                group_resource_name = _lookup_group_resource_name(session, normalized_group)
                payload = _http_get_json(
                    session,
                    f"{CLOUD_IDENTITY_BASE_URL}/{group_resource_name}/memberships",
                    params=params,
                )
            else:
                raise

        for membership in payload.get("memberships", []):
            member_key = membership.get("preferredMemberKey") or {}
            member_id = (member_key.get("id") or "").strip().lower()
            if not member_id:
                continue

            member_type = (membership.get("type") or "").strip().upper()
            if member_type == "GROUP":
                members.update(
                    _list_group_member_emails(
                        session,
                        member_id,
                        visited_groups=visited,
                        depth=depth + 1,
                    )
                )
            else:
                members.add(member_id)

        page_token = (payload.get("nextPageToken") or "").strip()
        if not page_token:
            break

    return members


def fetch_role_member_map() -> dict[str, frozenset[str]]:
    """Fetch fresh {role: frozenset(member_emails)} from Cloud Identity Groups API."""
    role_groups = get_configured_role_groups()
    if not role_groups:
        raise GoogleGroupsSyncError(
            "GOOGLE_GROUPS_RBAC_ENABLED is True but no GOOGLE_GROUP_* emails are configured."
        )

    session = _get_authorized_session()
    close_fn = getattr(session, "close", None)
    try:
        result: dict[str, frozenset[str]] = {}
        for role, group_email in role_groups.items():
            result[role] = frozenset(_list_group_member_emails(session, group_email))
        return result
    finally:
        if callable(close_fn):
            close_fn()


def get_role_member_map(*, force_refresh: bool = False) -> dict[str, frozenset[str]]:
    """Return cached {role: frozenset(member_emails)}, refreshing atomically when TTL expires."""
    global _role_members_cache
    ttl_seconds = max(0, int(getattr(settings, "GOOGLE_GROUPS_CACHE_TTL_SECONDS", 60)))

    with _cache_lock:
        now = time.monotonic()
        if not force_refresh and _role_members_cache is not None:
            expires_at, cached_map = _role_members_cache
            if now < expires_at:
                return cached_map

        fresh_map = fetch_role_member_map()
        _role_members_cache = (time.monotonic() + ttl_seconds, fresh_map)
        return fresh_map


def resolve_role_from_google_groups(email: str) -> str | None:
    """Resolve the highest-privilege CRM role for ``email`` from configured Google Groups.

    Returns ``None`` if the email is not a member of any configured CRM role group.
    Raises ``GoogleGroupsSyncError`` if Cloud Identity cannot be reached.
    """
    normalized_email = email.strip().lower()
    role_members = get_role_member_map()
    for role in ROLE_RESOLUTION_ORDER:
        if normalized_email in role_members.get(role, frozenset()):
            return role
    return None
