"""
Role-based access control tests.

For every protected page we check that:
- an anonymous visitor is sent to the login page, and
- every role that should NOT see the page gets HTTP 403.
"""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_user

# url name -> roles allowed to open it
PROTECTED_PAGES = {
    "core:dashboard_student": {Role.STUDENT},
    "core:dashboard_academic": {Role.ACADEMIC_SUPERVISOR},
    "core:dashboard_industry": {Role.INDUSTRY_SUPERVISOR},
    "core:dashboard_coordinator": {Role.COORDINATOR},
    "core:dashboard_admin": {Role.ADMIN},
    "core:audit_log": {Role.ADMIN},
    "accounts:user_list": {Role.ADMIN},
    "accounts:user_create": {Role.ADMIN},
    "accounts:student_import": {Role.ADMIN, Role.COORDINATOR},
    "accounts:student_import_template": {Role.ADMIN, Role.COORDINATOR},
    "accounts:coordinator_account_create": {Role.COORDINATOR},
    "accounts:industry_supervisor_list": {Role.COORDINATOR},
    "accounts:industry_supervisor_create": {Role.COORDINATOR},
    "organisations:list": {Role.COORDINATOR},
    "organisations:create": {Role.COORDINATOR},
    # Increment 2
    "submissions:mine": {Role.STUDENT},
    "submissions:create": {Role.STUDENT},
    "submissions:review_list": {Role.COORDINATOR},
    "documents:my_letter": {Role.STUDENT},
    "documents:letter_list": {Role.COORDINATOR},
    "accounts:academics": {Role.ADMIN},
    "accounts:programme_create": {Role.ADMIN},
    "notifications:announce": {Role.COORDINATOR, Role.ADMIN},
    "placements:supervision_log": {Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR},
    "placements:list": {Role.COORDINATOR},
    "placements:students": {Role.COORDINATOR},
    "documents:review_list": {Role.COORDINATOR},
    # Increment 3
    "logbooks:review_queue": {Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR},
    "assessments:criteria": {Role.ADMIN},
    "assessments:criterion_create": {Role.ADMIN},
    "core:settings": {Role.ADMIN},
    "reports:index": {Role.COORDINATOR, Role.ADMIN},
}


class RoleAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {role: make_user(role, username=f"user-{role}") for role in Role.values}
        # With a letter, the student's "upload acceptance letter" page opens instead of redirecting.
        from documents.letters import issue_letter
        issue_letter(cls.users[Role.STUDENT], by=cls.users[Role.STUDENT])

    def test_anonymous_users_are_redirected_to_login(self):
        for name in PROTECTED_PAGES:
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 302)
                self.assertIn(reverse("accounts:login"), response["Location"])

    def test_each_role_only_reaches_its_own_pages(self):
        for role, user in self.users.items():
            self.client.force_login(user)
            for name, allowed in PROTECTED_PAGES.items():
                with self.subTest(role=role, page=name):
                    status = self.client.get(reverse(name)).status_code
                    if role in allowed:
                        self.assertEqual(status, 200)
                    else:
                        self.assertEqual(status, 403)

    def test_dashboard_redirects_to_role_dashboard(self):
        self.client.force_login(self.users[Role.COORDINATOR])
        response = self.client.get(reverse("core:dashboard"))
        self.assertRedirects(response, reverse("core:dashboard_coordinator"))

    def test_inactive_user_cannot_log_in(self):
        user = self.users[Role.STUDENT]
        user.is_active = False
        user.save()
        response = self.client.post(
            reverse("accounts:login"), {"username": user.username, "password": "Str0ng-Test-Pass!"},
            REMOTE_ADDR="10.0.0.9",
        )
        self.assertEqual(response.status_code, 200)  # login page shown again
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_post_only_actions_reject_get(self):
        self.client.force_login(self.users[Role.ADMIN])
        target = self.users[Role.STUDENT]
        response = self.client.get(reverse("accounts:user_toggle_active", args=[target.pk]))
        self.assertEqual(response.status_code, 405)

    def test_unknown_record_returns_404(self):
        self.client.force_login(self.users[Role.ADMIN])
        response = self.client.get(reverse("accounts:user_edit", args=[999999]))
        self.assertEqual(response.status_code, 404)
