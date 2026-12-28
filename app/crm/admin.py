"""Django Admin configuration for core CRM models."""

from django.contrib import admin

from crm.models import Activity, Enrollment, Guardian, Student


class StudentInline(admin.TabularInline):
    model = Student
    extra = 0


@admin.register(Guardian)
class GuardianAdmin(admin.ModelAdmin):
    list_display = ("full_name", "tax_id_dni", "email", "phone", "masked_mandate", "is_active")
    list_filter = ("is_active",)
    search_fields = ("full_name", "email", "tax_id_dni", "phone")
    inlines = [StudentInline]

    @admin.display(description="SEPA Mandate")
    def masked_mandate(self, obj: Guardian) -> str:
        mandate = getattr(obj, "sepa_mandate", None)
        return mandate.masked_iban if mandate else "—"


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("full_name", "guardian", "grade", "birth_date", "is_active")
    list_filter = ("grade", "is_active")
    search_fields = ("full_name", "guardian__full_name", "allergies_medical_notes")


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "academic_term", "monthly_fee_eur", "active_enrollment_count", "max_capacity", "is_active")
    list_filter = ("category", "academic_term", "is_active")
    search_fields = ("name", "instructor_name")


@admin.register(Enrollment)
class EnrollmentAdmin(admin.ModelAdmin):
    list_display = ("student", "activity", "status", "discount_percent", "start_date")
    list_filter = ("status", "activity")
    search_fields = ("student__full_name", "activity__name")
