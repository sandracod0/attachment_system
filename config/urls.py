"""
Top-level URL configuration.

Each app owns its own urls.py; this file only includes them under a prefix.
Note there is no `static(MEDIA_URL, ...)` line: uploaded files are never
served directly, only through permission-checked download views.
"""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("", include("landing.urls")),  # public landing page at "/"
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("organisations/", include("organisations.urls")),
    path("placement-submissions/", include("applications.urls")),
    path("placements/", include("placements.urls")),
    path("documents/", include("documents.urls")),
    path("notifications/", include("notifications.urls")),
    path("logbooks/", include("logbooks.urls")),
    path("assessments/", include("assessments.urls")),
    path("reports/", include("reports.urls")),
    # Django's built-in admin site: a back-up tool for system administrators.
    path("django-admin/", admin.site.urls),
]

# Friendly error pages (templates/403.html, 404.html, 500.html) are picked up
# automatically by Django when DEBUG is False.
