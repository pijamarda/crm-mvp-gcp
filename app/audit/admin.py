"""Read-only Django Admin registration for immutable AuditLog."""

from django.contrib import admin

from audit.models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "action", "actor_email", "actor_role", "target_type", "target_id", "request_id")
    list_filter = ("action", "actor_role", "created_at")
    search_fields = ("actor_email", "target_type", "target_id", "request_id")
    readonly_fields = (
        "created_at",
        "actor_email",
        "actor_role",
        "action",
        "target_type",
        "target_id",
        "metadata",
        "request_id",
        "ip_address",
    )
    actions = None

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        return False
