"""Values every template needs (site name, the Role constants)."""

from django.conf import settings

from accounts.models import Role


def site(request):
    return {"SITE_NAME": settings.SITE_NAME, "Role": Role}
