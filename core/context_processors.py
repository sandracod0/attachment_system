"""Values every template needs (site name and full name, the Role constants)."""

from django.conf import settings

from accounts.models import Role


def site(request):
    return {"SITE_NAME": settings.SITE_NAME, "SITE_FULL_NAME": settings.SITE_FULL_NAME,
            "SITE_URL": settings.SITE_URL, "Role": Role}
