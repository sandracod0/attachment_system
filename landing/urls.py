from django.contrib.sitemaps.views import sitemap
from django.urls import path

from . import seo, views

app_name = "landing"

urlpatterns = [
    path("", views.home, name="home"),
    # Public site files (see landing/seo.py)
    path("robots.txt", seo.robots_txt, name="robots"),
    path("sitemap.xml", sitemap, {"sitemaps": seo.SITEMAPS}, name="sitemap"),
    path("llms.txt", seo.llms_txt, name="llms"),
    path(".well-known/security.txt", seo.security_txt, name="security_txt"),
    path("site.webmanifest", seo.web_manifest, name="manifest"),
    path("favicon.ico", seo.favicon_ico, name="favicon"),
]
