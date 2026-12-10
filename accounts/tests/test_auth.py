"""Login, forced password change, login throttling and audit logging."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.models import AuditLog
from core.tests.utils import PASSWORD, make_user


class LoginAndAuditTests(TestCase):
    def setUp(self):
        self.user = make_user(Role.STUDENT, username="stud")

    def login(self, password=PASSWORD, ip="10.0.0.1"):
        return self.client.post(
            reverse("accounts:login"),
            {"username": self.user.username, "password": password},
            REMOTE_ADDR=ip,
        )

    def test_successful_login_is_audited(self):
        response = self.login()
        self.assertRedirects(response, reverse("core:dashboard"), fetch_redirect_response=False)
        self.assertTrue(AuditLog.objects.filter(user=self.user, action="LOGIN").exists())

    def test_failed_login_is_audited(self):
        self.login(password="wrong")
        self.assertTrue(AuditLog.objects.filter(action="LOGIN_FAILED").exists())

    def test_account_is_locked_after_five_failures(self):
        for _ in range(5):
            self.login(password="wrong")
        # Even the correct password is now refused for this username + IP.
        response = self.login()
        self.assertEqual(response.status_code, 429)  # django-axes "Too Many Requests"
        self.assertNotIn("_auth_user_id", self.client.session)
        # A different IP address is not affected by this lockout.
        self.client.post(
            reverse("accounts:login"), {"username": self.user.username, "password": PASSWORD},
            REMOTE_ADDR="10.0.0.2",
        )
        self.assertIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class ForcedPasswordChangeTests(TestCase):
    def setUp(self):
        self.user = make_user(Role.STUDENT, username="newbie", must_change_password=True)
        self.client.force_login(self.user)

    def test_user_with_temporary_password_is_redirected(self):
        response = self.client.get(reverse("core:dashboard_student"))
        self.assertRedirects(response, reverse("accounts:password_change"))

    def test_changing_password_clears_the_flag(self):
        response = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD,
            "new_password1": "Brand-New-Pass-77",
            "new_password2": "Brand-New-Pass-77",
        })
        self.assertRedirects(response, reverse("core:dashboard"), fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)
        self.assertTrue(self.user.check_password("Brand-New-Pass-77"))
        self.assertEqual(self.client.get(reverse("core:dashboard_student")).status_code, 200)


class SessionSettingsTests(TestCase):
    def test_idle_timeout_settings(self):
        from django.conf import settings
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertEqual(settings.SESSION_COOKIE_AGE, 30 * 60)
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)
