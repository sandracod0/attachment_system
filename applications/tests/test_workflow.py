"""Application state transitions, enforced by applications/services.py."""

from unittest import mock

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from applications import services
from applications.models import Application, ApplicationStatus as S
from core.models import AuditLog
from core.tests.utils import make_application, make_user
from notifications.models import Notification
from placements.models import Placement


class ApplicationTransitionTests(TestCase):
    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.app = make_application(self.student)

    def submit(self, app=None):
        return services.submit_application(app or self.app, student=self.student)

    def decide(self, decision, comment="Reason given"):
        return services.decide_application(self.app, coordinator=self.coordinator, decision=decision, comment=comment)

    def test_allowed_transition_table(self):
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.DRAFT], {S.SUBMITTED})
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.APPROVED], set())
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.REJECTED], set())

    def test_draft_to_submitted(self):
        self.submit()
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.SUBMITTED)
        self.assertIsNotNone(self.app.submitted_at)
        # Coordinator is notified, and the action is audited.
        self.assertTrue(Notification.objects.filter(recipient=self.coordinator).exists())
        self.assertTrue(AuditLog.objects.filter(action="APPLICATION_SUBMITTED").exists())

    def test_cannot_decide_a_draft(self):
        with self.assertRaises(services.WorkflowError):
            self.decide(S.APPROVED)

    def test_approve_creates_placement(self):
        self.submit()
        placement = self.decide(S.APPROVED)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.APPROVED)
        self.assertEqual(placement.application, self.app)
        self.assertEqual(placement.start_date, self.app.proposed_start_date)
        self.assertEqual(placement.confirmed_by, self.coordinator)

    def test_approval_is_rolled_back_if_placement_creation_fails(self):
        """Approval and placement are one transaction: all or nothing."""
        self.submit()
        with mock.patch.object(Placement.objects, "create", side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                self.decide(S.APPROVED)
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.SUBMITTED)
        self.assertFalse(Placement.objects.exists())

    def test_return_then_edit_and_resubmit(self):
        self.submit()
        self.decide(S.RETURNED, "Fix the dates")
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.RETURNED)
        self.assertTrue(self.app.is_editable)
        self.submit()
        self.app.refresh_from_db()
        self.assertEqual(self.app.status, S.SUBMITTED)

    def test_return_and_reject_need_a_comment(self):
        self.submit()
        for decision in (S.RETURNED, S.REJECTED):
            with self.subTest(decision=decision), self.assertRaises(services.WorkflowError):
                self.decide(decision, comment="   ")

    def test_final_states_cannot_change(self):
        self.submit()
        self.decide(S.REJECTED)
        for action in (self.submit, lambda: self.decide(S.APPROVED)):
            with self.assertRaises(services.WorkflowError):
                action()

    def test_cannot_approve_twice(self):
        self.submit()
        self.decide(S.APPROVED)
        with self.assertRaises(services.WorkflowError):
            self.decide(S.APPROVED)
        self.assertEqual(Placement.objects.count(), 1)

    def test_student_can_submit_several_applications(self):
        """Allowed by design: a student may apply to several organisations at once,
        even after one application has been approved."""
        self.submit()
        self.decide(S.APPROVED)
        second = make_application(self.student)
        third = make_application(self.student)
        self.submit(second)
        self.submit(third)
        statuses = set(Application.objects.filter(student=self.student).values_list("status", flat=True))
        self.assertEqual(statuses, {S.APPROVED, S.SUBMITTED})

    def test_student_cannot_submit_someone_elses_application(self):
        other = make_user(Role.STUDENT, username="other")
        with self.assertRaises(services.WorkflowError):
            services.submit_application(self.app, student=other)

    def test_status_change_emails_the_student(self):
        self.submit()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.decide(S.APPROVED)
        self.assertEqual(mail.outbox[0].to, [self.student.email])


class ApplicationViewTests(TestCase):
    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.client.force_login(self.student)

    def test_student_creates_and_submits_through_the_website(self):
        from core.tests.utils import make_org
        from django.utils import timezone
        from datetime import timedelta
        org = make_org()
        start = timezone.localdate() + timedelta(days=10)
        response = self.client.post(reverse("applications:create"), {
            "organisation": org.pk, "proposed_start_date": start,
            "proposed_end_date": start + timedelta(weeks=12),
        })
        app = Application.objects.get(student=self.student)
        self.assertRedirects(response, reverse("applications:detail", args=[app.pk]))
        self.assertEqual(app.status, S.DRAFT)
        self.client.post(reverse("applications:submit", args=[app.pk]))
        app.refresh_from_db()
        self.assertEqual(app.status, S.SUBMITTED)

    def test_form_rejects_bad_dates(self):
        from core.tests.utils import make_org
        from django.utils import timezone
        from datetime import timedelta
        today = timezone.localdate()
        response = self.client.post(reverse("applications:create"), {
            "organisation": make_org().pk, "proposed_start_date": today - timedelta(days=1),
            "proposed_end_date": today - timedelta(days=5),
        })
        errors = response.context["form"].errors
        self.assertIn("proposed_start_date", errors)
        self.assertIn("proposed_end_date", errors)

    def test_submitted_application_cannot_be_edited(self):
        app = make_application(self.student, status=S.SUBMITTED)
        response = self.client.get(reverse("applications:edit", args=[app.pk]))
        self.assertRedirects(response, reverse("applications:detail", args=[app.pk]))

    def test_coordinator_approves_and_is_sent_to_placement(self):
        app = make_application(self.student, status=S.SUBMITTED)
        self.client.force_login(self.coordinator)
        response = self.client.post(reverse("applications:review", args=[app.pk]),
                                    {"decision": S.APPROVED, "comment": ""})
        placement = Placement.objects.get(application=app)
        self.assertRedirects(response, reverse("placements:detail", args=[placement.pk]))

    def test_coordinator_cannot_see_drafts(self):
        app = make_application(self.student, status=S.DRAFT)
        self.client.force_login(self.coordinator)
        self.assertEqual(self.client.get(reverse("applications:review", args=[app.pk])).status_code, 404)


class SeveralPlacementsTests(TestCase):
    def test_my_placement_lists_all_when_student_has_several(self):
        from core.tests.utils import make_placement
        student = make_user(Role.STUDENT, username="busy")
        make_placement(student)
        make_placement(student)
        self.client.force_login(student)
        response = self.client.get(reverse("placements:mine"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["placements"]), 2)
