from django.urls import path

from accounts.views import dev_switch_persona

app_name = "accounts"

urlpatterns = [
    path("dev-switch/", dev_switch_persona, name="dev_switch_persona"),
]
