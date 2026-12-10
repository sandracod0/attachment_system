"""
Audit logging helpers.

`log_action()` is the single function the rest of the project calls to
write an AuditLog row. The signal receivers at the bottom record logins,
logouts and failed logins automatically, using Django's built-in
authentication signals.
"""

from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.dispatch import receiver

from .models import AuditLog


def get_client_ip(request):
    """Return the client's IP address, or None if there is no request."""
    if request is None:
        return None
    # REMOTE_ADDR is set by the web server and cannot be faked by the client.
    # (Behind a trusted reverse proxy you would read X-Forwarded-For instead.)
    return request.META.get("REMOTE_ADDR")


def log_action(user, action, obj_description="", request=None):
    """Write one audit entry. `user` may be None for anonymous actions."""
    if user is not None and not getattr(user, "is_authenticated", False):
        user = None
    return AuditLog.objects.create(
        user=user,
        action=action,
        object_description=str(obj_description)[:255],
        ip_address=get_client_ip(request),
    )


@receiver(user_logged_in)
def _on_login(sender, request, user, **kwargs):
    log_action(user, "LOGIN", f"User {user.username} logged in", request)


@receiver(user_logged_out)
def _on_logout(sender, request, user, **kwargs):
    if user is not None:
        log_action(user, "LOGOUT", f"User {user.username} logged out", request)


@receiver(user_login_failed)
def _on_login_failed(sender, credentials, request=None, **kwargs):
    # Django already removes the password from `credentials`; we only keep
    # the username that was tried.
    username = credentials.get("username", "")
    log_action(None, "LOGIN_FAILED", f"Failed login for username '{username}'", request)
