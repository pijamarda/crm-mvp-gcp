"""Forms for Guardians, Students, Activities, Enrollments, and Legacy CSV Import."""

from __future__ import annotations

from django import forms

from crm.models import Activity, Enrollment, Guardian, Student


class GuardianForm(forms.ModelForm):
    class Meta:
        model = Guardian
        fields = ["full_name", "tax_id_dni", "email", "phone", "address", "notes", "is_active"]
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "input-field"}),
            "tax_id_dni": forms.TextInput(attrs={"class": "input-field font-mono", "placeholder": "00000000T"}),
            "email": forms.EmailInput(attrs={"class": "input-field"}),
            "phone": forms.TextInput(attrs={"class": "input-field", "placeholder": "+34 600 000 000"}),
            "address": forms.TextInput(attrs={"class": "input-field"}),
            "notes": forms.Textarea(attrs={"class": "input-field", "rows": 3}),
        }


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = ["guardian", "full_name", "birth_date", "grade", "allergies_medical_notes", "is_active"]
        widgets = {
            "guardian": forms.Select(attrs={"class": "input-field"}),
            "full_name": forms.TextInput(attrs={"class": "input-field"}),
            "birth_date": forms.DateInput(attrs={"class": "input-field", "type": "date"}),
            "grade": forms.TextInput(attrs={"class": "input-field", "placeholder": "4º Primaria"}),
            "allergies_medical_notes": forms.Textarea(attrs={"class": "input-field", "rows": 2}),
        }


class ActivityForm(forms.ModelForm):
    class Meta:
        model = Activity
        fields = [
            "name",
            "category",
            "schedule_text",
            "instructor_name",
            "academic_term",
            "monthly_fee_eur",
            "max_capacity",
            "is_active",
        ]
        widgets = {
            "name": forms.TextInput(attrs={"class": "input-field"}),
            "category": forms.TextInput(attrs={"class": "input-field", "placeholder": "Sports / Arts / STEM / Languages"}),
            "schedule_text": forms.TextInput(attrs={"class": "input-field", "placeholder": "Mon & Wed 16:30–17:30"}),
            "instructor_name": forms.TextInput(attrs={"class": "input-field"}),
            "academic_term": forms.TextInput(attrs={"class": "input-field"}),
            "monthly_fee_eur": forms.NumberInput(attrs={"class": "input-field", "step": "0.01"}),
            "max_capacity": forms.NumberInput(attrs={"class": "input-field", "min": "1"}),
        }


class EnrollmentForm(forms.ModelForm):
    class Meta:
        model = Enrollment
        fields = ["student", "activity", "status", "discount_percent", "start_date"]
        widgets = {
            "student": forms.Select(attrs={"class": "input-field"}),
            "activity": forms.Select(attrs={"class": "input-field"}),
            "status": forms.Select(attrs={"class": "input-field"}),
            "discount_percent": forms.NumberInput(attrs={"class": "input-field", "step": "0.5", "min": "0", "max": "100"}),
            "start_date": forms.DateInput(attrs={"class": "input-field", "type": "date"}),
        }


MAX_CSV_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB


class LegacyCSVUploadForm(forms.Form):
    csv_file = forms.FileField(
        label="Google Sheets Export (UTF-8 CSV)",
        help_text="Upload a UTF-8 CSV matching the legacy spreadsheet template (max 2 MB).",
        widget=forms.ClearableFileInput(attrs={"class": "input-field", "accept": ".csv,text/csv"}),
    )

    def clean_csv_file(self):
        uploaded = self.cleaned_data["csv_file"]
        if uploaded.size and uploaded.size > MAX_CSV_UPLOAD_BYTES:
            raise forms.ValidationError("CSV file exceeds the 2 MB maximum upload size.")
        return uploaded
