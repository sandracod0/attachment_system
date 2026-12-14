"""
Forgotten-password flow and the welcome email.

Rules being proven:
- passwords are never sent by email, only one-time links
- the reset page never reveals whether an email address has an account
- links work once, and expire
- resetting clears the "temporary password" flag and any login lockout
- reset emails are rate-limited per IP address
"""

import re
from datetime import datetime, timedelta
from unittest import mock

from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, TransactionTestCase
from django.urls import reverse

from accounts import services
from accounts.models import Role
from core.models import AuditLog
from core.tests.utils import PASSWORD, make_user

LINK = re.compile(r"https?://[^\s]+/accounts/password/reset/[^\s]+/[^\s]+/")


class PasswordResetTests(TestCase):
    def setUp(self):
        cache.clear()  # the reset throttle uses the cache
        self.user = make_user(Role.STUDENT, username="forgetful", must_change_password=True)

    def request_reset(self, email, ip="10.1.1.1"):
        return self.client.post(reverse("accounts:password_reset"), {"email": email}, REMOTE_ADDR=ip)

    def reset_link(self):
        return LINK.search(mail.outbox[-1].body).group(0)

    def test_known_email_gets_a_link_not_a_password(self):
        response = self.request_reset(self.user.email)
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        self.assertIn(self.user.username, body)
        self.assertRegex(body, LINK)
        self.assertNotIn(PASSWORD, body)
        self.assertTrue(AuditLog.objects.filter(action="PASSWORD_RESET_REQUESTED").exists())

    def test_unknown_email_looks_the_same_and_sends_nothing(self):
        response = self.request_reset("nobody@example.com")
        self.assertRedirects(response, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)

    def test_inactive_accounts_get_no_email(self):
        self.user.is_active = False
        self.user.save()
        self.request_reset(self.user.email)
        self.assertEqual(len(mail.outbox), 0)

    def test_full_reset_flow(self):
        self.request_reset(self.user.email)
        link = self.reset_link()
        # Django swaps the token for a session key and redirects to a "set-password" URL.
        response = self.client.get(link, follow=True)
        self.assertTrue(response.context["validlink"])
        set_url = response.redirect_chain[-1][0]
        response = self.client.post(set_url, {"new_password1": "Fresh-Pass-2026", "new_password2": "Fresh-Pass-2026"})
        self.assertRedirects(response, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Fresh-Pass-2026"))
        self.assertFalse(self.user.must_change_password)  # chosen by the user, so not temporary
        # The same link cannot be used twice.
        self.client.logout()
        response = self.client.get(link, follow=True)
        self.assertFalse(response.context["validlink"])

    def test_expired_link_is_refused(self):
        self.request_reset(self.user.email)
        link = self.reset_link()
        # Pretend 25 hours have passed (links last PASSWORD_LINK_HOURS = 24).
        later = datetime.now() + timedelta(hours=25)
        with mock.patch.object(default_token_generator, "_now", return_value=later):
            response = self.client.get(link, follow=True)
        self.assertFalse(response.context["validlink"])

    def test_reset_lifts_a_login_lockout(self):
        for _ in range(5):
            self.client.post(reverse("accounts:login"), {"username": self.user.username, "password": "bad"},
                             REMOTE_ADDR="10.9.9.9")
        locked = self.client.post(reverse("accounts:login"), {"username": self.user.username, "password": PASSWORD},
                                  REMOTE_ADDR="10.9.9.9")
        self.assertEqual(locked.status_code, 429)
        self.request_reset(self.user.email)
        response = self.client.get(self.reset_link(), follow=True)
        self.client.post(response.redirect_chain[-1][0],
                         {"new_password1": "Fresh-Pass-2026", "new_password2": "Fresh-Pass-2026"})
        response = self.client.post(reverse("accounts:login"),
                                    {"username": self.user.username, "password": "Fresh-Pass-2026"},
                                    REMOTE_ADDR="10.9.9.9")
        self.assertEqual(response.status_code, 302)

    def test_reset_requests_are_rate_limited_per_ip(self):
        for _ in range(7):
            self.request_reset(self.user.email, ip="10.2.2.2")
        self.assertEqual(len(mail.outbox), 5)  # PASSWORD_RESET_LIMIT_PER_HOUR
        self.assertTrue(AuditLog.objects.filter(action="PASSWORD_RESET_THROTTLED").exists())
        # Another IP address is not affected.
        self.request_reset(self.user.email, ip="10.3.3.3")
        self.assertEqual(len(mail.outbox), 6)


class WelcomeEmailTests(TestCase):
    def test_new_account_email_has_a_set_password_link_and_no_password(self):
        admin = make_user(Role.ADMIN, username="boss")
        with self.captureOnCommitCallbacks(execute=True):
            user, temp_password = services.create_user(
                created_by=admin, role=Role.COORDINATOR, username="newcoord",
                first_name="New", last_name="Coord", email="newcoord@example.com",
            )
        body = mail.outbox[0].body
        self.assertIn("newcoord", body)
        self.assertNotIn(temp_password, body)
        link = LINK.search(body).group(0)
        # The link lets the new user choose a password directly.
        response = self.client.get(link, follow=True)
        self.assertTrue(response.context["validlink"])


class LoginPageTests(TestCase):
    def test_error_message_does_not_reveal_which_part_was_wrong(self):
        user = make_user(Role.STUDENT, username="real")
        wrong_password = self.client.post(reverse("accounts:login"), {"username": "real", "password": "x"},
                                          REMOTE_ADDR="10.5.5.5")
        unknown_user = self.client.post(reverse("accounts:login"), {"username": "ghost", "password": "x"},
                                        REMOTE_ADDR="10.5.5.6")
        user.is_active = False
        user.save()
        inactive = self.client.post(reverse("accounts:login"), {"username": "real", "password": PASSWORD},
                                    REMOTE_ADDR="10.5.5.7")
        messages = {tuple(r.context["form"].non_field_errors()) for r in (wrong_password, unknown_user, inactive)}
        self.assertEqual(len(messages), 1)
        self.assertContains(wrong_password, "The username or password is incorrect")

    def test_sign_in_page_links_to_reset(self):
        response = self.client.get(reverse("accounts:login"))
        self.assertContains(response, reverse("accounts:password_reset"))
        self.assertContains(response, 'autocomplete="current-password"')


class WelcomeEmailStatusTests(TransactionTestCase):
    """The Login details page tells the administrator what happened to each email.

    TransactionTestCase runs without a wrapping transaction, exactly like a real
    request, so the email is sent as soon as the account is saved."""

    def create(self):
        admin = make_user(Role.ADMIN, username="boss")
        self.client.force_login(admin)
        return self.client.post(reverse("accounts:user_create"), {
            "first_name": "New", "last_name": "Person", "username": "newbie", "email": "newbie@example.com",
            "role": Role.COORDINATOR,
        })

    def test_sent(self):
        response = self.create()  # tests use Django's in-memory email backend
        self.assertContains(response, '<span class="badge badge-soft badge-soft-success">Sent</span>', html=True)
        self.assertEqual(mail.outbox[0].to, ["newbie@example.com"])
        self.assertNotContains(response, "Emails are not being sent yet")

    def test_printed_in_terminal_in_development_mode(self):
        from django.test import override_settings
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend"):
            response = self.create()
        self.assertContains(response, "Emails are not being sent yet")
        self.assertContains(response, "Printed in terminal")

    def test_failure_is_reported_and_account_still_created(self):
        from unittest import mock
        with mock.patch("accounts.services.send_mail", side_effect=OSError("mail server unreachable")):
            response = self.create()
        self.assertContains(response, "Failed")
        from accounts.models import User
        self.assertTrue(User.objects.filter(username="newbie").exists())
