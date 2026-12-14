"""Tests for the public landing page."""

import re
from pathlib import Path

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_user
from landing import content

SPRITE = Path(settings.BASE_DIR) / "static" / "img" / "icons.svg"


class LandingPageTests(TestCase):
    def get(self):
        return self.client.get(reverse("landing:home"))

    def test_home_page_is_public(self):
        response = self.get()
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "landing/index.html")
        self.assertContains(response, "Smarter Attachment Management.")
        self.assertContains(response, "Transform the Way University Attachments Are Managed.")
        self.assertContains(response, settings.SITE_FULL_NAME)

    def test_every_navigation_anchor_has_a_section(self):
        html = self.get().content.decode()
        for _, anchor in content.NAV_LINKS:
            with self.subTest(anchor=anchor):
                self.assertIn(f'href="#{anchor}"', html)
                self.assertIn(f'id="{anchor}"', html)

    def test_buttons_lead_to_real_pages_for_visitors(self):
        response = self.get()
        self.assertContains(response, f'href="{reverse("accounts:login")}"')
        self.assertContains(response, 'href="#features"')            # Explore Features
        self.assertNotContains(response, reverse("core:dashboard"))

    def test_signed_in_users_get_a_dashboard_button(self):
        self.client.force_login(make_user(Role.STUDENT, username="stud"))
        response = self.get()
        self.assertContains(response, "Open dashboard")
        self.assertContains(response, f'href="{reverse("core:dashboard")}"')
        self.assertNotContains(response, ">Get Started<")

    def test_page_has_exactly_one_h1(self):
        html = self.get().content.decode()
        self.assertEqual(len(re.findall(r"<h1[\s>]", html)), 1)

    def test_every_icon_used_exists_in_the_sprite(self):
        """Catches a forgotten icon (which would show as an empty box)."""
        sprite_ids = set(re.findall(r'<symbol id="([a-z0-9-]+)"', SPRITE.read_text()))
        html = self.get().content.decode()
        used = set(re.findall(r'icons\.svg(?:\?v=\d+)?#([a-z0-9-]+)', html))
        self.assertTrue(used)
        self.assertEqual(used - sprite_ids, set())

    def test_no_external_resources(self):
        """Everything the page LOADS (scripts, styles, icons, images) is served locally, so it
        works offline (e.g. at a panel demo). Canonical / Open Graph tags are full addresses
        by design: they are links for search engines, not files the browser downloads."""
        html = self.get().content.decode()
        self.assertEqual(re.findall(r'<(?:script|img)[^>]+src="https?://', html), [])
        self.assertEqual(re.findall(r'<link rel="(?:stylesheet|icon|apple-touch-icon|manifest)"[^>]+href="https?://', html), [])

    def test_placeholder_links_are_marked(self):
        html = self.get().content.decode()
        self.assertEqual(html.count("data-placeholder="), len(content.SOCIAL))


class RenamedBrandTests(TestCase):
    def test_site_is_called_dams_everywhere(self):
        self.assertEqual(settings.SITE_NAME, "DAMS")
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, "DAMS")
        self.assertNotContains(response, "AttachTrack")


class CacheBustingTests(TestCase):
    """Our own CSS/JS/icon files carry ?v=<change time>, so browsers never mix an
    old cached style.css with a new page (which breaks colours and icons)."""

    def test_own_static_files_are_versioned(self):
        for url in (reverse("landing:home"), reverse("accounts:login")):
            html = self.client.get(url).content.decode()
            with self.subTest(page=url):
                self.assertRegex(html, r"/static/css/style\.css\?v=\d+")
                self.assertRegex(html, r"/static/js/main\.js\?v=\d+")
                self.assertNotRegex(html, r'/static/css/style\.css"')
        html = self.client.get(reverse("landing:home")).content.decode()
        self.assertRegex(html, r"/static/css/landing\.css\?v=\d+")
        self.assertRegex(html, r"/static/img/icons\.svg\?v=\d+#")
