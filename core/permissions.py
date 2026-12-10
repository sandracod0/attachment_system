"""
Reusable role-based access control.

Two tools do the same job, one for each style of view:
- `@role_required(...)` decorator for function-based views
- `RoleRequiredMixin` for class-based views

Rules:
- Not logged in  -> redirect to the login page.
- Wrong role     -> HTTP 403 (PermissionDenied), shown as a friendly page.

Object-level checks (e.g. "is this *your* record?") are done separately
in each app by filtering querysets to what the user may see, so a guessed
URL returns 404.
"""

from functools import wraps

from django.contrib.auth.mixins import AccessMixin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def user_has_role(user, *roles):
    """True if the user is logged in, active and has one of `roles`."""
    return bool(user and user.is_authenticated and user.is_active and user.role in roles)


def role_required(*roles):
    """Decorator: allow the view only for users with one of the given roles."""

    def decorator(view_func):
        @wraps(view_func)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not user_has_role(request.user, *roles):
                raise PermissionDenied
            return view_func(request, *args, **kwargs)

        return wrapper

    return decorator


class RoleRequiredMixin(AccessMixin):
    """Mixin for class-based views. Set `allowed_roles = (Role.X, ...)`."""

    allowed_roles = ()

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()  # redirects to login
        if not user_has_role(request.user, *self.allowed_roles):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
