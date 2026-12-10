"""Logbook workflow, week rules, overdue calculation and access control."""

from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.models import SystemSettings
from core.tests.utils import make_supervised_placement, make_user
from logbooks import services
from logbooks.models import EntryStatus as E, Feedback, LogbookEntry
from placements.models import PlacementStatus, SupervisorAllocation


def entry_data(week, **extra):
    data = {"week_number": week, "activities": "Did things", "skills_gained": "Learnt things", "challenges": ""}
    data.update(extra)
    return data


class LogbookWorkflowTests(TestCase):
    def setUp(self):
        self.placement, self.academic, self.industry = make_supervised_placement()
        self.student = self.placement.student
        self.entry = LogbookEntry.objects.create(placement=self.placement, week_number=1,
                                                 activities="a", skills_gained="b")

    def submit(self):
        return services.submit_entry(self.entry, student=self.student)

    def review(self, decision, reviewer=None, comment="Looks fine"):
        return services.review_entry(self.entry, reviewer=reviewer or self.academic, decision=decision, comment=comment)

    def test_draft_submitted_approved(self):
        self.submit()
        self.review(E.APPROVED)
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, E.APPROVED)
        self.assertTrue(self.entry.is_locked)
        self.assertEqual(self.entry.reviewed_by, self.academic)

    def test_returned_entry_can_be_resubmitted(self):
        self.submit()
        self.review(E.RETURNED, comment="Add more detail")
        self.entry.refresh_from_db()
        self.assertTrue(self.entry.is_editable)
        self.submit()
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, E.SUBMITTED)

    def test_approved_entry_is_locked(self):
        self.submit()
        self.review(E.APPROVED)
        with self.assertRaises(services.LogbookError):
            self.submit()
        with self.assertRaises(services.LogbookError):
            self.review(E.RETURNED, comment="changed my mind")
        # The edit page refuses too.
        self.client.force_login(self.student)
        response = self.client.post(reverse("logbooks:edit", args=[self.entry.pk]), entry_data(1, activities="hacked"))
        self.assertRedirects(response, reverse("logbooks:detail", args=[self.entry.pk]))
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.activities, "a")

    def test_cannot_review_a_draft(self):
        with self.assertRaises(services.LogbookError):
            self.review(E.APPROVED)

    def test_returning_needs_a_comment_and_creates_feedback(self):
        self.submit()
        with self.assertRaises(services.LogbookError):
            self.review(E.RETURNED, comment=" ")
        self.review(E.RETURNED, reviewer=self.industry, comment="Explain the tools")
        self.assertEqual(Feedback.objects.get().author, self.industry)

    def test_only_current_supervisors_can_review(self):
        self.submit()
        stranger = make_user(Role.ACADEMIC_SUPERVISOR, username="stranger")
        coordinator = make_user(Role.COORDINATOR, username="coord")
        for user in (stranger, coordinator, self.student):
            with self.subTest(user=user.username), self.assertRaises(services.LogbookError):
                self.review(E.APPROVED, reviewer=user)
        # After re-allocation the old academic supervisor loses the right to review.
        SupervisorAllocation.objects.update(is_active=False)
        SupervisorAllocation.objects.create(placement=self.placement, academic_supervisor=stranger)
        with self.assertRaises(services.LogbookError):
            self.review(E.APPROVED, reviewer=self.academic)
        self.review(E.APPROVED, reviewer=stranger)

    def test_notifications(self):
        self.submit()
        self.assertTrue(self.academic.notifications.filter(message__contains="week 1").exists())
        self.assertTrue(self.industry.notifications.filter(message__contains="week 1").exists())
        self.review(E.APPROVED)
        self.assertTrue(self.student.notifications.filter(message__contains="approved").exists())


class WeekRuleTests(TestCase):
    def setUp(self):
        # Started 15 days ago: weeks 1, 2 and 3 have begun.
        self.placement, self.academic, _ = make_supervised_placement(start_days_ago=15)
        self.student = self.placement.student
        self.client.force_login(self.student)

    def post_new(self, week, **extra):
        return self.client.post(reverse("logbooks:create", args=[self.placement.pk]), entry_data(week, **extra))

    def test_total_weeks(self):
        self.assertEqual(services.total_weeks(self.placement), 12)

    def test_student_writes_and_submits_through_the_website(self):
        self.post_new(2, submit="1")
        entry = LogbookEntry.objects.get(week_number=2)
        self.assertEqual(entry.status, E.SUBMITTED)

    def test_future_weeks_are_not_allowed(self):
        response = self.post_new(4)
        self.assertIn("week_number", response.context["form"].errors)
        self.assertFalse(LogbookEntry.objects.exists())

    def test_one_entry_per_week(self):
        self.post_new(1)
        self.post_new(1)
        self.assertEqual(LogbookEntry.objects.filter(week_number=1).count(), 1)

    def test_completed_placement_logbook_is_read_only(self):
        self.placement.status = PlacementStatus.COMPLETED
        self.placement.save()
        self.post_new(1)
        self.assertFalse(LogbookEntry.objects.exists())

    def test_overdue_weeks(self):
        start = date(2026, 1, 5)  # a Monday
        self.placement.start_date, self.placement.end_date = start, start + timedelta(weeks=12)
        self.placement.save()
        today = start + timedelta(days=20)  # Monday of week 3 is day 14; week 2 ended on day 13
        self.assertEqual(services.due_weeks(self.placement, today, grace_days=0), [1, 2])
        self.assertEqual(services.due_weeks(self.placement, today, grace_days=7), [1])
        LogbookEntry.objects.create(placement=self.placement, week_number=1, activities="a",
                                    skills_gained="b", status=E.APPROVED)
        LogbookEntry.objects.create(placement=self.placement, week_number=2, activities="a",
                                    skills_gained="b", status=E.DRAFT)  # a draft still counts as missing
        self.assertEqual(services.missing_weeks(self.placement, today, grace_days=0), [2])

    def test_grace_days_come_from_system_settings(self):
        settings = SystemSettings.load()
        settings.logbook_grace_days = 100
        settings.save()
        self.assertEqual(services.due_weeks(self.placement), [])


class LogbookAccessTests(TestCase):
    def setUp(self):
        self.placement, self.academic, self.industry = make_supervised_placement("alice")
        self.entry = LogbookEntry.objects.create(placement=self.placement, week_number=1, activities="a",
                                                 skills_gained="b", status=E.SUBMITTED)
        self.other_placement, self.other_academic, _ = make_supervised_placement("bob")

    def test_other_student_and_other_supervisor_get_404(self):
        urls = [reverse("logbooks:placement", args=[self.placement.pk]),
                reverse("logbooks:detail", args=[self.entry.pk])]
        for user in (self.other_placement.student, self.other_academic, make_user(Role.ADMIN, username="adm")):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertIn(self.client.get(url).status_code, (403, 404))
        self.client.force_login(self.other_placement.student)
        self.assertEqual(self.client.get(reverse("logbooks:edit", args=[self.entry.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("logbooks:submit", args=[self.entry.pk])).status_code, 404)

    def test_review_view_rejects_wrong_users(self):
        url = reverse("logbooks:review", args=[self.entry.pk])
        self.client.force_login(self.placement.student)
        self.assertEqual(self.client.post(url, {"decision": "approved"}).status_code, 403)
        self.client.force_login(self.other_academic)
        self.assertEqual(self.client.post(url, {"decision": "approved"}).status_code, 404)
        self.client.force_login(self.academic)
        self.client.post(url, {"decision": "approved"})
        self.entry.refresh_from_db()
        self.assertEqual(self.entry.status, E.APPROVED)

    def test_review_queue_shows_only_own_students(self):
        LogbookEntry.objects.create(placement=self.other_placement, week_number=1, activities="a",
                                    skills_gained="b", status=E.SUBMITTED)
        self.client.force_login(self.academic)
        response = self.client.get(reverse("logbooks:review_queue"))
        self.assertEqual(list(response.context["entries"]), [self.entry])
