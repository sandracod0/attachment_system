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


class SecurityHeadersMiddleware:
    """
    Adds two browser security headers to every response.

    Content-Security-Policy (CSP): the browser may only run scripts, load
    styles, fonts and images, and submit forms to THIS site. If an attacker
    ever managed to inject a <script> into a page, the browser would refuse
    to run it. All our JavaScript is in files under /static/, so no inline
    scripts are needed ('unsafe-inline' is only allowed for style="" attributes).

    Permissions-Policy: switches off browser features DAMS never uses
    (camera, microphone, location, payments...).

    The other standard headers (X-Content-Type-Options, X-Frame-Options,
    Referrer-Policy, HSTS, Cross-Origin-Opener-Policy) are set by Django's
    SecurityMiddleware from config/settings.py.
    """

    CSP = "; ".join([
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self'",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])
    PERMISSIONS = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", self.CSP)
        response.headers.setdefault("Permissions-Policy", self.PERMISSIONS)
        return response
