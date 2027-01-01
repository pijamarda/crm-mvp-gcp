"""Django Admin configuration enforcing Google Groups as the single source of truth for RBAC."""

from __future__ import annotations

from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.models import Group

from accounts.google_groups import get_configured_role_groups, is_google_groups_rbac_enabled
from accounts.roles import get_user_role

User = get_user_model()

try:
    admin.site.unregister(User)
except admin.sites.NotRegistered:
    pass

try:
    admin.site.unregister(Group)
except admin.sites.NotRegistered:
    pass


@admin.register(Group)
class ManagedGroupAdmin(GroupAdmin):
    """Read-only view of CRM role groups when Google Groups RBAC is enabled."""

    def has_add_permission(self, request):
        if is_google_groups_rbac_enabled():
            return False
        return super().has_add_permission(request)

    def has_change_permission(self, request, obj=None):
        if is_google_groups_rbac_enabled():
            return False
        return super().has_change_permission(request, obj=obj)

    def has_delete_permission(self, request, obj=None):
        if is_google_groups_rbac_enabled():
            return False
        return super().has_delete_permission(request, obj=obj)


@admin.register(User)
class ManagedUserAdmin(UserAdmin):
    """Locks role & permission fields in Django Admin when Google Groups RBAC is active."""

    list_display = ("username", "email", "first_name", "last_name", "crm_role", "is_active")
    list_filter = ("is_active", "groups")

    @admin.display(description="CRM Role")
    def crm_role(self, obj) -> str:
        return get_user_role(obj) or "None"

    def has_add_permission(self, request):
        if is_google_groups_rbac_enabled():
            return False
        return super().has_add_permission(request)

    def get_readonly_fields(self, request, obj=None):
        readonly = list(super().get_readonly_fields(request, obj=obj))
        if is_google_groups_rbac_enabled():
            for field in ("username", "email", "groups", "user_permissions", "is_staff", "is_superuser"):
                if field not in readonly:
                    readonly.append(field)
        return tuple(readonly)

    def change_view(self, request, object_id, form_url="", extra_context=None):
        if is_google_groups_rbac_enabled() and request.method == "GET":
            role_groups = get_configured_role_groups()
            group_summary = ", ".join(f"{role}: {email}" for role, email in role_groups.items())
            messages.info(
                request,
                "Roles and permissions are managed exclusively via Google Groups "
                f"({group_summary}). Edit group memberships in Google Admin Console; "
                "only 'Active' can be toggled here as an emergency kill-switch.",
            )
        return super().change_view(request, object_id, form_url=form_url, extra_context=extra_context)

    def save_model(self, request, obj, form, change):
        if is_google_groups_rbac_enabled() and change and obj.pk:
            # Defense-in-depth: never allow Django Admin POSTs to alter staff/superuser flags
            db_obj = User.objects.get(pk=obj.pk)
            obj.is_staff = db_obj.is_staff
            obj.is_superuser = db_obj.is_superuser
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        if is_google_groups_rbac_enabled():
            # Defense-in-depth: never allow Django Admin POSTs to alter groups/permissions
            for formset in formsets:
                self.save_formset(request, form, formset, change=change)
            return
        super().save_related(request, form, formsets, change)
