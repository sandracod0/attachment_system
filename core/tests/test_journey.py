"""The student's 7-step journey tracker follows the records."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.journey import student_journey
from core.tests.utils import make_letter, make_submission, make_supervised_placement, make_user


def states(student):
    return [s["state"] for s in student_journey(student)["steps"]]


class JourneyTests(TestCase):
    def test_new_student_starts_at_the_letter(self):
        student = make_user(Role.STUDENT, username="new")
        self.assertEqual(states(student), ["current", "todo", "todo", "todo", "todo", "todo", "todo"])
        self.assertEqual(student_journey(student)["next"]["url"], reverse("documents:my_letter"))

    def test_with_a_letter_the_student_searches_and_uploads(self):
        student = make_user(Role.STUDENT, username="s")
        make_letter(student)
        self.assertEqual(states(student)[:4], ["done", "current", "current", "todo"])

    def test_waiting_for_verification(self):
        student = make_user(Role.STUDENT, username="s")
        make_letter(student)
        make_submission(student, status="under_verification")
        self.assertEqual(states(student)[:5], ["done", "done", "done", "current", "todo"])

    def test_resubmission_and_rejection_need_attention(self):
        student = make_user(Role.STUDENT, username="s")
        make_letter(student)
        sub = make_submission(student, status="resubmission_required")
        self.assertEqual(states(student)[2], "failed")
        sub.status = "rejected"
        sub.save()
        self.assertEqual(states(student)[1:4], ["current", "current", "failed"])

    def test_running_attachment(self):
        placement, academic, _ = make_supervised_placement("run", start_days_ago=28)
        journey = student_journey(placement.student)
        self.assertEqual([s["state"] for s in journey["steps"]][:6], ["done"] * 5 + ["failed"])  # logbooks overdue
        self.assertIn(str(academic), journey["steps"][4]["text"])

    def test_dashboard_shows_the_journey(self):
        student = make_user(Role.STUDENT, username="s")
        self.client.force_login(student)
        response = self.client.get(reverse("core:dashboard_student"))
        self.assertContains(response, "Generate introduction letter")
        self.assertContains(response, "Not yet applied for placement")
