"""
ForcePasswordChangeMiddleware

New accounts receive a temporary password. Until the user chooses their own
password (`must_change_password` is False), every page request is redirected
to the change-password page. Doing this in middleware means we cannot forget
it on any single view.
"""

from django.conf import settings
from django.shortcuts import redirect
from django.urls import reverse


class ForcePasswordChangeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and getattr(user, "must_change_password", False):
            allowed = {
                reverse("accounts:password_change"),
                reverse("accounts:logout"),
            }
            static_prefix = "/" + settings.STATIC_URL.lstrip("/")
            if request.path not in allowed and not request.path.startswith(static_prefix):
                return redirect("accounts:password_change")
        return self.get_response(request)
