"""
Public "site files" that search engines, AI crawlers, browsers and security
researchers look for at fixed addresses:

  /robots.txt                 which pages crawlers may visit (AI crawlers welcome)
  /sitemap.xml                list of public pages (Django's sitemap framework)
  /llms.txt                   plain-language summary of the site for AI tools
  /.well-known/security.txt   who to contact about a security problem (RFC 9116)
  /site.webmanifest           name, colours and icons when "installed" on a phone
  /favicon.ico                classic icon that many browsers still request

All addresses are built from SITE_URL (.env) so they are correct once hosted.
Private pages (dashboards etc.) need a login anyway; robots.txt and the
noindex tag in base.html also keep them out of search results.
"""

from datetime import timedelta

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.contrib.staticfiles import finders
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from . import content

# Private areas: crawlers have no business there (they all require a login).
PRIVATE_PREFIXES = [
    "/dashboard/", "/placement-submissions/", "/placements/", "/documents/", "/logbooks/",
    "/assessments/", "/reports/", "/notifications/", "/organisations/", "/settings/",
    "/audit-log/", "/django-admin/", "/accounts/users/", "/accounts/profile/",
    "/accounts/password/", "/accounts/industry-supervisors/", "/media/",
]


def site_url(path=""):
    return settings.SITE_URL + path


@require_GET
@cache_control(max_age=86400, public=True)
def robots_txt(request):
    lines = [
        f"# {settings.SITE_NAME}: {settings.SITE_FULL_NAME}",
        "# Search engines and AI crawlers are welcome on the public pages.",
        "# Everything else needs a login and is not useful to crawl.",
        "User-agent: *",
        "Allow: /",
        *[f"Disallow: {prefix}" for prefix in PRIVATE_PREFIXES],
        "",
        f"Sitemap: {site_url(reverse('landing:sitemap'))}",
        "",
    ]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


class PublicPagesSitemap(Sitemap):
    """The only pages worth listing: everything else is behind a login."""

    changefreq = "monthly"

    def items(self):
        return ["landing:home", "accounts:login"]

    def location(self, item):
        return reverse(item)

    def priority(self, item):
        return 1.0 if item == "landing:home" else 0.5


SITEMAPS = {"public": PublicPagesSitemap}


@require_GET
@cache_control(max_age=86400, public=True)
def llms_txt(request):
    """Markdown summary for AI assistants, following the llms.txt proposal (llmstxt.org)."""
    features = "\n".join(f"- **{f['title']}**: {'; '.join(f['points'])}." for f in content.FEATURES)
    steps = "\n".join(f"{i}. **{s['title']}**: {s['text']}" for i, s in enumerate(content.STEPS, 1))
    text = f"""# {settings.SITE_NAME}: {settings.SITE_FULL_NAME}

> {settings.SITE_NAME} is a web platform that manages university students' industrial attachment:
> official introduction letters, verification of placement acceptance letters, supervisor allocation,
> documents, weekly electronic logbooks, supervision records, assessment, notifications and reports.
> Students find their own placements; {settings.SITE_NAME} does not list organisations or match students to them.

Accounts are issued by the university's attachment office; there is no public sign-up.
Five roles use the system: students, academic supervisors, industry supervisors,
attachment coordinators and system administrators. Each role sees only what it needs.

## Public pages

- [Home]({site_url(reverse('landing:home'))}): what {settings.SITE_NAME} does and how it works
- [Sign in]({site_url(reverse('accounts:login'))}): for users with an account from the attachment office

## Features

{features}

## How it works

{steps}

## Notes

- All other pages require signing in and contain private student records.
- Contact: {content.CONTACT['email']} ({content.CONTACT['office']})
"""
    return HttpResponse(text, content_type="text/plain; charset=utf-8")


@require_GET
def security_txt(request):
    """RFC 9116: tells security researchers how to report a problem."""
    expires = (timezone.now() + timedelta(days=365)).replace(microsecond=0).isoformat()
    text = (
        f"Contact: mailto:{settings.SECURITY_CONTACT_EMAIL}\n"
        f"Expires: {expires}\n"
        "Preferred-Languages: en\n"
        f"Canonical: {site_url('/.well-known/security.txt')}\n"
    )
    return HttpResponse(text, content_type="text/plain; charset=utf-8")


@require_GET
@cache_control(max_age=86400, public=True)
def web_manifest(request):
    return JsonResponse({
        "name": f"{settings.SITE_NAME}: {settings.SITE_FULL_NAME}",
        "short_name": settings.SITE_NAME,
        "start_url": "/",
        "display": "standalone",
        "background_color": "#F8FAFC",
        "theme_color": "#102A43",
        "icons": [
            {"src": static("img/icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("img/icon-512.png"), "sizes": "512x512", "type": "image/png"},
        ],
    }, content_type="application/manifest+json")


@require_GET
@cache_control(max_age=604800, public=True)
def favicon_ico(request):
    path = finders.find("img/favicon.ico")
    if not path:
        raise Http404
    return FileResponse(open(path, "rb"), content_type="image/x-icon")
