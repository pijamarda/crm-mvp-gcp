"""Root URL configuration for School Extra-Activities CRM."""

from django.contrib import admin
from django.urls import include, path

from config.security import healthz

admin.site.site_header = "School Extra-Activities CRM — Admin"
admin.site.site_title = "School CRM Admin"
admin.site.index_title = "Administration"

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("healthz/", healthz),
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls")),
    path("billing/", include("billing.urls")),
    path("audit/", include("audit.urls")),
    path("", include("crm.urls")),
]
