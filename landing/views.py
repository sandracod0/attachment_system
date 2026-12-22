"""The public landing page."""

import json

from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from django.utils.safestring import mark_safe

from . import content


def structured_data():
    """
    schema.org JSON-LD describing the site, so search engines understand what
    DAMS is. Built only from fixed text in content.py and settings (never user
    input). "<", ">" and "&" are escaped so the JSON cannot end the <script> tag.
    """
    home = settings.SITE_URL + reverse("landing:home")
    data = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "name": settings.SITE_NAME,
                "alternateName": settings.SITE_FULL_NAME,
                "url": home,
                "inLanguage": "en",
            },
            {
                "@type": "SoftwareApplication",
                "name": f"{settings.SITE_NAME}: {settings.SITE_FULL_NAME}",
                "applicationCategory": "EducationalApplication",
                "operatingSystem": "Web browser",
                "url": home,
                "description": "Manages university students' industrial attachment: introduction letters, placement "
                               "verification, supervisor allocation, documents, weekly logbooks, assessment and reports.",
                "featureList": [f["title"].capitalize() for f in content.FEATURES],
            },
        ],
    }
    text = json.dumps(data, ensure_ascii=False)
    text = text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return mark_safe(text)  # safe: fixed text, and the characters that could break out are escaped


def home(request):
    """Show the landing page to everyone. Signed-in users see an
    "Open dashboard" button instead of "Login" / "Get started"."""
    return render(request, "landing/index.html", {
        "nav_links": content.NAV_LINKS,
        "hero_points": content.HERO_POINTS,
        "audiences": content.AUDIENCES,
        "values": content.VALUES,
        "features": content.FEATURES,
        "steps": content.STEPS,
        "why": content.WHY,
        "comparison": content.COMPARISON,
        "footer_platform": content.FOOTER_PLATFORM,
        "contact": content.CONTACT,
        "social": content.SOCIAL,
        "structured_data": structured_data(),
    })
