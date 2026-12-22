"""Placement submission rules, enforced by applications/services.py."""

import shutil
import tempfile
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role
from applications import services
from applications.models import PlacementSubmission, SubmissionStatus as S
from core.models import AuditLog, SystemSettings
from core.tests.utils import PDF_BYTES, make_letter, make_org, make_submission, make_user, upload
from documents.models import Document, DocumentStatus, DocumentType
from notifications.models import Notification
from organisations.models import Organisation
from placements.models import Placement

TEMP_MEDIA = tempfile.mkdtemp()


def form_data(**overrides):
    start = timezone.localdate() + timedelta(days=10)
    data = {
        "organisation_name": "Lakeview Software Ltd", "organisation_address": "Kenyatta Avenue, Nakuru",
        "organisation_email": "hr@lakeview.example.com", "organisation_phone": "0712345678",
        "department": "Software Development", "position": "Intern",
        "start_date": start.isoformat(), "end_date": (start + timedelta(weeks=12)).isoformat(),
    }
    data.update(overrides)
    return data


def letter_file(name="acceptance.pdf"):
    return upload(name, PDF_BYTES, "application/pdf")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class SubmissionTransitionTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        make_letter(self.student)

    def submit(self, student=None, **overrides):
        from applications.forms import SubmissionForm
        form = SubmissionForm(data=form_data(**overrides), files={"acceptance_letter": letter_file()})
        self.assertTrue(form.is_valid(), form.errors)
        return services.create_submission(form, student=student or self.student)

    def decide(self, sub, decision, comment="Reason given"):
        return services.decide_submission(sub, coordinator=self.coordinator, decision=decision, comment=comment)

    def test_allowed_transition_table(self):
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.RESUBMISSION_REQUIRED], {S.SUBMITTED})
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.APPROVED], set())
        self.assertEqual(services.ALLOWED_TRANSITIONS[S.REJECTED], set())

    def test_submission_saves_details_letter_and_link_to_introduction_letter(self):
        sub = self.submit()
        self.assertEqual(sub.status, S.SUBMITTED)
        self.assertIsNotNone(sub.submitted_at)
        self.assertEqual(sub.introduction_letter, self.student.introduction_letters.get())
        self.assertIsNone(sub.organisation)  # no organisation record until approval
        doc = sub.acceptance_letter
        self.assertEqual(doc.document_type, DocumentType.ACCEPTANCE_LETTER)
        self.assertEqual(doc.owner, self.student)
        self.assertTrue(Notification.objects.filter(recipient=self.coordinator).exists())
        self.assertTrue(AuditLog.objects.filter(action="SUBMISSION_CREATED").exists())

    def test_introduction_letter_is_required_first(self):
        other = make_user(Role.STUDENT, username="noletter")
        with self.assertRaisesMessage(services.WorkflowError, "introduction letter"):
            self.submit(student=other)

    def test_only_one_open_submission_at_a_time(self):
        self.submit()
        with self.assertRaises(services.WorkflowError):
            self.submit(organisation_name="Another Ltd")
        self.assertEqual(PlacementSubmission.objects.count(), 1)

    def test_new_submission_allowed_after_rejection(self):
        sub = self.submit()
        self.decide(sub, S.REJECTED)
        second = self.submit(organisation_name="Another Ltd")
        self.assertEqual(second.status, S.SUBMITTED)

    def test_submissions_can_be_closed(self):
        config = SystemSettings.load()
        config.submissions_open = False
        config.save()
        with self.assertRaisesMessage(services.WorkflowError, "closed"):
            self.submit()

    def test_start_verification_notifies_student(self):
        sub = self.submit()
        services.start_verification(sub, coordinator=self.coordinator)
        sub.refresh_from_db()
        self.assertEqual(sub.status, S.UNDER_VERIFICATION)
        self.assertTrue(Notification.objects.filter(recipient=self.student, message__contains="verifying").exists())

    def test_approve_creates_placement_organisation_record_and_verifies_letter(self):
        sub = self.submit()
        services.start_verification(sub, coordinator=self.coordinator)
        placement = self.decide(sub, S.APPROVED)
        sub.refresh_from_db()
        self.assertEqual(sub.status, S.APPROVED)
        self.assertEqual(placement.submission, sub)
        self.assertEqual(placement.start_date, sub.start_date)
        self.assertEqual(placement.confirmed_by, self.coordinator)
        self.assertEqual(sub.organisation.name, "Lakeview Software Ltd")
        self.assertEqual(sub.acceptance_letter.status, DocumentStatus.VERIFIED)

    def test_approval_reuses_existing_organisation_record(self):
        existing = make_org("LAKEVIEW SOFTWARE LTD")
        sub = self.submit()
        self.decide(sub, S.APPROVED)
        sub.refresh_from_db()
        self.assertEqual(sub.organisation, existing)
        self.assertEqual(Organisation.objects.count(), 1)

    def test_approval_is_rolled_back_if_placement_creation_fails(self):
        """Approval and placement are one transaction: all or nothing."""
        sub = self.submit()
        with mock.patch.object(Placement.objects, "create", side_effect=RuntimeError("disk full")):
            with self.assertRaises(RuntimeError):
                self.decide(sub, S.APPROVED)
        sub.refresh_from_db()
        self.assertEqual(sub.status, S.SUBMITTED)
        self.assertFalse(Placement.objects.exists())
        self.assertFalse(Organisation.objects.exists())

    def test_resubmission_required_then_correct_and_resubmit(self):
        from applications.forms import SubmissionForm
        sub = self.submit()
        self.decide(sub, S.RESUBMISSION_REQUIRED, "The dates do not match the letter")
        sub.refresh_from_db()
        self.assertTrue(sub.is_editable)
        self.assertEqual(sub.acceptance_letter.status, DocumentStatus.REJECTED)
        start = timezone.localdate() + timedelta(days=20)
        form = SubmissionForm(data=form_data(start_date=start.isoformat(),
                                             end_date=(start + timedelta(weeks=12)).isoformat()),
                              files={"acceptance_letter": letter_file("corrected.pdf")}, instance=sub)
        self.assertTrue(form.is_valid(), form.errors)
        services.resubmit(form, student=self.student)
        sub.refresh_from_db()
        self.assertEqual(sub.status, S.SUBMITTED)
        self.assertEqual(sub.start_date, start)
        self.assertEqual(sub.documents.count(), 2)  # the old letter is kept as history
        self.assertEqual(sub.acceptance_letter.original_name, "corrected.pdf")

    def test_reject_and_resubmission_need_a_comment(self):
        sub = self.submit()
        for decision in (S.RESUBMISSION_REQUIRED, S.REJECTED):
            with self.subTest(decision=decision), self.assertRaises(services.WorkflowError):
                self.decide(sub, decision, comment="   ")

    def test_final_states_cannot_change(self):
        sub = self.submit()
        self.decide(sub, S.REJECTED)
        for decision in (S.APPROVED, S.RESUBMISSION_REQUIRED):
            with self.subTest(decision=decision), self.assertRaises(services.WorkflowError):
                self.decide(sub, decision)

    def test_cannot_approve_twice(self):
        sub = self.submit()
        self.decide(sub, S.APPROVED)
        with self.assertRaises(services.WorkflowError):
            self.decide(sub, S.APPROVED)
        self.assertEqual(Placement.objects.count(), 1)

    def test_student_cannot_resubmit_someone_elses_submission(self):
        from applications.forms import SubmissionForm
        sub = self.submit()
        self.decide(sub, S.RESUBMISSION_REQUIRED)
        other = make_user(Role.STUDENT, username="other")
        form = SubmissionForm(data=form_data(), files={}, instance=sub)
        self.assertTrue(form.is_valid(), form.errors)
        with self.assertRaises(services.WorkflowError):
            services.resubmit(form, student=other)

    def test_decision_emails_the_student(self):
        sub = self.submit()
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.decide(sub, S.APPROVED)
        self.assertEqual(mail.outbox[0].to, [self.student.email])


class AttachmentStatusTests(TestCase):
    """The seven statuses shown to students, coordinators and in reports."""

    def test_all_seven_statuses(self):
        student = make_user(Role.STUDENT, username="s")
        self.assertEqual(services.attachment_status(student), "Not yet applied for placement")
        make_letter(student)
        self.assertEqual(services.attachment_status(student), "Awaiting placement")
        sub = make_submission(student, status=S.SUBMITTED)
        for status in S:
            sub.status = status
            sub.save()
            with self.subTest(status=status):
                self.assertEqual(services.attachment_status(student), status.label)


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class SubmissionViewTests(TestCase):
    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.client.force_login(self.student)

    def test_without_a_letter_the_upload_page_sends_you_to_the_letter(self):
        response = self.client.get(reverse("submissions:create"))
        self.assertRedirects(response, reverse("documents:my_letter"))

    def test_student_uploads_acceptance_letter_through_the_website(self):
        make_letter(self.student)
        response = self.client.post(reverse("submissions:create"), {**form_data(), "acceptance_letter": letter_file()})
        sub = PlacementSubmission.objects.get(student=self.student)
        self.assertRedirects(response, reverse("submissions:detail", args=[sub.pk]))
        self.assertEqual(sub.status, S.SUBMITTED)
        self.assertEqual(Document.objects.filter(submission=sub).count(), 1)

    def test_acceptance_letter_is_required(self):
        make_letter(self.student)
        response = self.client.post(reverse("submissions:create"), form_data())
        self.assertIn("acceptance_letter", response.context["form"].errors)
        self.assertFalse(PlacementSubmission.objects.exists())

    def test_form_rejects_bad_dates(self):
        make_letter(self.student)
        today = timezone.localdate()
        response = self.client.post(reverse("submissions:create"), {
            **form_data(start_date=today.isoformat(), end_date=(today - timedelta(days=5)).isoformat()),
            "acceptance_letter": letter_file()})
        self.assertIn("end_date", response.context["form"].errors)

    def test_form_rejects_a_disguised_file(self):
        make_letter(self.student)
        fake = upload("letter.pdf", b"MZ\x90\x00 this is a program", "application/pdf")
        response = self.client.post(reverse("submissions:create"), {**form_data(), "acceptance_letter": fake})
        self.assertIn("acceptance_letter", response.context["form"].errors)

    def test_submitted_submission_cannot_be_edited(self):
        sub = make_submission(self.student, status=S.SUBMITTED)
        response = self.client.get(reverse("submissions:edit", args=[sub.pk]))
        self.assertRedirects(response, reverse("submissions:detail", args=[sub.pk]))

    def test_coordinator_approves_and_is_sent_to_placement(self):
        sub = make_submission(self.student, status=S.SUBMITTED)
        Document.objects.create(owner=self.student, submission=sub, document_type=DocumentType.ACCEPTANCE_LETTER,
                                file=letter_file(), original_name="acceptance.pdf")
        self.client.force_login(self.coordinator)
        response = self.client.post(reverse("submissions:review", args=[sub.pk]),
                                    {"decision": S.APPROVED, "comment": ""})
        placement = Placement.objects.get(submission=sub)
        self.assertRedirects(response, reverse("placements:detail", args=[placement.pk]))

    def test_verification_dashboard_lists_waiting_submissions_oldest_first(self):
        first = make_submission(self.student, status=S.SUBMITTED)
        second = make_submission(make_user(Role.STUDENT, username="s2"), status=S.UNDER_VERIFICATION)
        make_submission(make_user(Role.STUDENT, username="s3"), status=S.APPROVED)
        self.client.force_login(self.coordinator)
        response = self.client.get(reverse("submissions:review_list"))
        self.assertEqual(list(response.context["object_list"]), [first, second])

    def test_students_cannot_open_the_verification_dashboard(self):
        self.assertEqual(self.client.get(reverse("submissions:review_list")).status_code, 403)


class SeveralPlacementsTests(TestCase):
    def test_my_placement_lists_all_when_student_has_several(self):
        """Older records may hold more than one placement; the page still copes."""
        from core.tests.utils import make_placement
        student = make_user(Role.STUDENT, username="busy")
        make_placement(student)
        make_placement(student)
        self.client.force_login(student)
        response = self.client.get(reverse("placements:mine"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["placements"]), 2)
