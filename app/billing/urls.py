from django.urls import path

from billing import views

app_name = "billing"

urlpatterns = [
    path("", views.invoice_list, name="invoice_list"),
    path("generate/", views.generate_batch_view, name="generate_batch"),
    path("invoices/<int:invoice_id>/pay/", views.record_payment_view, name="record_payment"),
    path("guardians/<int:guardian_id>/mandate/", views.mandate_edit, name="mandate_edit"),
    path("mandates/<int:mandate_id>/reveal/", views.reveal_iban, name="reveal_iban"),
    path("mandates/<int:mandate_id>/mask/", views.mask_iban_fragment, name="mask_iban"),
    path("export/sepa.csv", views.sepa_export_csv, name="sepa_export_csv"),
]
