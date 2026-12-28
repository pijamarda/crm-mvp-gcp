"""Forms for SEPA mandates, invoice generation, and payment recording."""

from __future__ import annotations

from decimal import Decimal

from django import forms
from django.utils import timezone

from billing.crypto import validate_sepa_iban
from billing.models import PaymentMethod, SepaMandate


class SepaMandateForm(forms.ModelForm):
    iban_input = forms.CharField(
        label="SEPA IBAN",
        max_length=42,
        required=True,
        help_text="Stored encrypted at rest (ISO 13616 MOD-97 validated). Example: ES91 2100 0418 4502 0005 1332",
        widget=forms.TextInput(attrs={"class": "input-field font-mono", "placeholder": "ES91 2100 0418 4502 0005 1332"}),
    )

    class Meta:
        model = SepaMandate
        fields = ["mandate_ref", "account_holder_name", "bic", "signed_date", "is_active"]
        widgets = {
            "mandate_ref": forms.TextInput(attrs={"class": "input-field font-mono"}),
            "account_holder_name": forms.TextInput(attrs={"class": "input-field"}),
            "bic": forms.TextInput(attrs={"class": "input-field font-mono", "placeholder": "CAIXESBBXXX"}),
            "signed_date": forms.DateInput(attrs={"class": "input-field", "type": "date"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Never pre-populate plaintext IBAN into HTML input fields
        if self.instance and self.instance.pk:
            self.fields["iban_input"].required = False
            self.fields["iban_input"].help_text = (
                f"Currently stored: {self.instance.masked_iban}. Leave blank to keep existing encrypted IBAN."
            )

    def clean_iban_input(self) -> str:
        raw = (self.cleaned_data.get("iban_input") or "").strip()
        if not raw:
            if self.instance and self.instance.pk:
                return ""
            raise forms.ValidationError("IBAN is required for a new SEPA mandate.")
        return validate_sepa_iban(raw)

    def save(self, commit: bool = True) -> SepaMandate:
        mandate: SepaMandate = super().save(commit=False)
        iban = self.cleaned_data.get("iban_input")
        if iban:
            mandate.set_iban(iban)
        if commit:
            mandate.save()
        return mandate


class GenerateInvoicesForm(forms.Form):
    billing_year = forms.IntegerField(
        min_value=2024,
        max_value=2035,
        initial=lambda: timezone.localdate().year,
        widget=forms.NumberInput(attrs={"class": "input-field"}),
    )
    billing_month = forms.ChoiceField(
        choices=[(m, f"{m:02d}") for m in range(1, 13)],
        initial=lambda: timezone.localdate().month,
        widget=forms.Select(attrs={"class": "input-field"}),
    )


class RecordPaymentForm(forms.Form):
    amount_eur = forms.DecimalField(
        min_value=Decimal("0.01"),
        max_digits=10,
        decimal_places=2,
        widget=forms.NumberInput(attrs={"class": "input-field", "step": "0.01"}),
    )
    method = forms.ChoiceField(
        choices=PaymentMethod.choices,
        widget=forms.Select(attrs={"class": "input-field"}),
    )
    reference = forms.CharField(
        max_length=80,
        required=False,
        widget=forms.TextInput(attrs={"class": "input-field", "placeholder": "SEPA-REM-2026-10"}),
    )
