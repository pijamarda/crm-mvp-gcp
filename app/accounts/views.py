"""Account views (strictly local-only dev persona switcher)."""

from __future__ import annotations

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.roles import DEMO_PERSONA_BY_EMAIL


@require_POST
def dev_switch_persona(request: HttpRequest) -> HttpResponse:
    if not (settings.DEBUG and getattr(settings, "AUTH_MODE", "iap") == "dev"):
        raise Http404("Dev persona switcher is disabled.")

    email = request.POST.get("email", "").strip().lower()
    if email in DEMO_PERSONA_BY_EMAIL:
        request.session["dev_persona_email"] = email

    next_url = request.POST.get("next") or request.META.get("HTTP_REFERER") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = "/"
    return redirect(next_url)
