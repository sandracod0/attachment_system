"""Launch checklist: SEO basics, site files and security headers."""

import json
import re

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_user


class SiteFilesTests(TestCase):
    def test_robots_txt_allows_crawlers_and_points_to_the_sitemap(self):
        r = self.client.get("/robots.txt")
        text = r.content.decode()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "text/plain; charset=utf-8")
        self.assertIn("User-agent: *\nAllow: /", text)
        self.assertNotIn("Disallow: /\n", text)           # nothing blanket-blocked (AI crawlers welcome)
        self.assertIn("Disallow: /dashboard/", text)       # private areas are excluded
        self.assertRegex(text, r"Sitemap: https?://\S+/sitemap\.xml")

    def test_sitemap_lists_public_pages_only(self):
        r = self.client.get("/sitemap.xml")
        self.assertEqual(r.status_code, 200)
        locs = re.findall(r"<loc>(.*?)</loc>", r.content.decode())
        self.assertEqual(len(locs), 2)
        self.assertTrue(locs[0].endswith("/") and locs[1].endswith("/accounts/login/"))

    def test_llms_txt(self):
        r = self.client.get("/llms.txt")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.decode().startswith("# DAMS"))

    def test_security_txt_has_required_fields(self):
        text = self.client.get("/.well-known/security.txt").content.decode()
        self.assertIn("Contact: mailto:", text)
        self.assertIn("Expires: ", text)

    def test_favicon_and_manifest(self):
        r = self.client.get("/favicon.ico")
        self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/x-icon"))
        manifest = json.loads(self.client.get("/site.webmanifest").content)
        self.assertEqual(manifest["short_name"], "DAMS")


class HeadTagsTests(TestCase):
    def test_landing_page_has_all_seo_tags(self):
        html = self.client.get("/").content.decode()
        for tag in ['<html lang="en">', 'name="description"', 'content="index, follow"', 'rel="canonical"',
                    'property="og:image"', 'name="twitter:card"', 'rel="icon"', 'rel="apple-touch-icon"', 'rel="manifest"']:
            with self.subTest(tag=tag):
                self.assertIn(tag, html)
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual([g["@type"] for g in data["@graph"]], ["WebSite", "SoftwareApplication"])

    def test_private_pages_are_noindex(self):
        self.client.force_login(make_user(Role.STUDENT, username="stud"))
        html = self.client.get(reverse("core:dashboard_student")).content.decode()
        self.assertIn('<meta name="robots" content="noindex, nofollow">', html)
        self.assertNotIn('rel="canonical"', html)

    def test_landing_page_does_not_load_the_animation_library(self):
        self.assertNotIn("anime.umd.min.js", self.client.get("/").content.decode())

    def test_no_inline_scripts_or_event_handlers(self):
        """Needed for the strict Content-Security-Policy (script-src 'self')."""
        self.client.force_login(make_user(Role.ADMIN, username="adm"))
        for url in ("/", reverse("accounts:user_list"), reverse("reports:report", args=["logbook-status"])):
            html = self.client.get(url).content.decode()
            with self.subTest(url=url):
                self.assertEqual(re.findall(r"<script>(?!\s*</script>)", html), [])
                self.assertEqual(re.findall(r'\son(click|load|submit|change)="', html), [])


class SecurityHeadersTests(TestCase):
    def test_headers_on_every_response(self):
        r = self.client.get("/")
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
        self.assertIn("camera=()", r["Permissions-Policy"])
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertEqual(r["X-Frame-Options"], "DENY")


@override_settings(DEBUG=False)
class ErrorPagesTests(TestCase):
    def test_custom_404_page(self):
        r = self.client.get("/this-page-does-not-exist/")
        self.assertEqual(r.status_code, 404)
        self.assertContains(r, "Page not found · DAMS", status_code=404)
        self.assertNotContains(r, "Traceback", status_code=404)

    def test_custom_403_page(self):
        self.client.force_login(make_user(Role.STUDENT, username="stud"))
        r = self.client.get(reverse("organisations:list"))
        self.assertContains(r, "Access denied · DAMS", status_code=403)
