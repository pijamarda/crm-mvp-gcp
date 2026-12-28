"""Django Admin for billing models — strictly masks IBANs everywhere."""

from django import forms
from django.contrib import admin

from billing.crypto import validate_sepa_iban
from billing.models import Invoice, InvoiceLine, Payment, SepaMandate


class SepaMandateAdminForm(forms.ModelForm):
    new_iban = forms.CharField(
        required=False,
        label="Set / Replace SEPA IBAN",
        help_text="Enter a valid European SEPA IBAN to encrypt and store. Existing plaintext IBAN is never shown here.",
    )

    class Meta:
        model = SepaMandate
        fields = ("guardian", "mandate_ref", "account_holder_name", "bic", "signed_date", "is_active")

    def clean_new_iban(self):
        raw = (self.cleaned_data.get("new_iban") or "").strip()
        if not raw and not self.instance.pk:
            raise forms.ValidationError("IBAN is required when creating a SEPA mandate.")
        return validate_sepa_iban(raw) if raw else ""

    def save(self, commit=True):
        obj = super().save(commit=False)
        if self.cleaned_data.get("new_iban"):
            obj.set_iban(self.cleaned_data["new_iban"])
        if commit:
            obj.save()
        return obj


@admin.register(SepaMandate)
class SepaMandateAdmin(admin.ModelAdmin):
    form = SepaMandateAdminForm
    list_display = ("mandate_ref", "guardian", "account_holder_name", "masked_iban_display", "is_active", "signed_date")
    list_filter = ("is_active", "iban_country")
    search_fields = ("mandate_ref", "guardian__full_name", "account_holder_name", "iban_last4")
    readonly_fields = ("masked_iban_display", "iban_country", "iban_last4", "created_at", "updated_at")
    exclude = ("iban_encrypted",)

    @admin.display(description="IBAN (Masked)")
    def masked_iban_display(self, obj: SepaMandate) -> str:
        return obj.masked_iban if obj.pk else "—"


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_number", "guardian", "billing_period", "total_eur", "status", "due_date")
    list_filter = ("status", "billing_year", "billing_month")
    search_fields = ("invoice_number", "guardian__full_name", "guardian__email")
    inlines = [InvoiceLineInline, PaymentInline]


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("invoice", "amount_eur", "method", "reference", "paid_at", "recorded_by")
    list_filter = ("method", "paid_at")
    search_fields = ("reference", "invoice__invoice_number")
