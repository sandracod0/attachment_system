"""The public landing page."""

from django.shortcuts import render

from . import content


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
    })
