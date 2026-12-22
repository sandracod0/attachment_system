"""
The complete attachment journey through the website, the way real users
click through it: account creation -> introduction letter -> acceptance
letter -> verification -> supervisors -> logbook and progress report ->
supervision -> assessments -> completion.
"""

import shutil
import tempfile
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from applications.models import PlacementSubmission, SubmissionStatus
from assessments.models import AssessmentCriterion
from core.journey import student_journey
from core.tests.utils import PDF_BYTES, make_org, make_programme, make_user, upload
from documents.models import Document, IntroductionLetter
from logbooks.models import LogbookEntry
from placements.models import PlacementStatus, SupervisionActivity

TEMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class FullWorkflowTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def as_user(self, user):
        self.client.force_login(user)

    def test_student_journey_from_account_to_completion(self):
        admin = make_user(Role.ADMIN, username="adm")
        coordinator = make_user(Role.COORDINATOR, username="coord")
        academic = make_user(Role.ACADEMIC_SUPERVISOR, username="acad")
        programme = make_programme()

        # 1. The administrator creates the student's account (no self-registration).
        self.as_user(admin)
        self.client.post(reverse("accounts:user_create"), {
            "first_name": "Faith", "last_name": "Njeri", "username": "faith", "email": "faith@example.com",
            "role": Role.STUDENT, "registration_number": "S13/20001/22", "programme": programme.pk,
            "year_of_study": 3, "phone": "0103123811",
        })
        student = User.objects.get(username="faith")
        self.assertEqual(student.student_profile.programme, programme)
        student.must_change_password = False
        student.save()
        self.assertEqual(student_journey(student)["done"], 0)

        # 2. The student generates and downloads the introduction letter.
        self.as_user(student)
        self.client.post(reverse("documents:my_letter"))
        letter = IntroductionLetter.objects.get(student=student)
        self.assertEqual(self.client.get(reverse("documents:letter_download", args=[letter.pk])).status_code, 200)

        # 3-4. They find a placement themselves, then upload the acceptance letter.
        start = timezone.localdate() - timedelta(weeks=2)
        self.client.post(reverse("submissions:create"), {
            "organisation_name": "Lakeview Software Ltd", "organisation_address": "Kenyatta Avenue, Nakuru",
            "department": "Software Development", "position": "Intern",
            "start_date": start.isoformat(), "end_date": (start + timedelta(weeks=2, days=1)).isoformat(),
            "acceptance_letter": upload("acceptance.pdf", PDF_BYTES, "application/pdf"),
        })
        sub = PlacementSubmission.objects.get(student=student)
        self.assertEqual(sub.introduction_letter, letter)

        # 5-6. The coordinator verifies and approves it.
        self.as_user(coordinator)
        self.client.post(reverse("submissions:start", args=[sub.pk]))
        self.client.post(reverse("submissions:review", args=[sub.pk]), {"decision": SubmissionStatus.APPROVED})
        sub.refresh_from_db()
        self.assertEqual(sub.status, SubmissionStatus.APPROVED)
        placement = sub.placement

        # Supervisors: an industry supervisor is registered at the new organisation record.
        industry = make_user(Role.INDUSTRY_SUPERVISOR, username="ind", organisation=sub.organisation)
        self.client.post(reverse("placements:allocate", args=[placement.pk]),
                         {"academic_supervisor": academic.pk, "industry_supervisor": industry.pk})
        self.assertEqual(placement.active_allocation.academic_supervisor, academic)

        # Attachment: logbook weeks and a progress report.
        self.as_user(student)
        for week in (1, 2):
            self.client.post(reverse("logbooks:create", args=[placement.pk]), {
                "week_number": week, "activities": "Built a report page.", "skills_gained": "Django.",
                "challenges": "", "submit": "1"})
        self.client.post(reverse("documents:upload_placement", args=[placement.pk]), {
            "document_type": "progress_report", "file": upload("progress.pdf", PDF_BYTES, "application/pdf")})
        report = Document.objects.get(placement=placement, document_type="progress_report")

        # The academic supervisor reviews, records a visit and verifies the report.
        self.as_user(academic)
        for entry in LogbookEntry.objects.filter(placement=placement):
            self.client.post(reverse("logbooks:review", args=[entry.pk]), {"decision": "approved", "comment": "Good."})
        self.client.post(reverse("placements:supervision_add", args=[placement.pk]), {
            "activity_date": timezone.localdate().isoformat(), "kind": "physical_visit", "notes": "Visited."})
        self.client.post(reverse("documents:review", args=[report.pk]), {"decision": "verified"})
        self.assertEqual(LogbookEntry.objects.filter(placement=placement, status="approved").count(), 2)
        self.assertTrue(SupervisionActivity.objects.filter(placement=placement).exists())

        # Both supervisors submit their assessments.
        for assessor, kind in ((academic, "academic"), (industry, "industry")):
            self.as_user(assessor)
            scores = {f"criterion_{c.pk}": c.max_marks // 2
                      for c in AssessmentCriterion.objects.filter(is_active=True, assessor_type=kind)}
            self.client.post(reverse("assessments:assess", args=[placement.pk]),
                             {**scores, "comments": "Well done.", "submit": "1"})

        # The coordinator marks the attachment completed.
        self.as_user(coordinator)
        self.client.post(reverse("placements:update", args=[placement.pk]), {
            "start_date": placement.start_date.isoformat(), "end_date": placement.end_date.isoformat(),
            "status": PlacementStatus.COMPLETED})
        placement.refresh_from_db()
        self.assertEqual(placement.status, PlacementStatus.COMPLETED)

        # Every step of the student's journey is now done.
        journey = student_journey(student)
        self.assertEqual([s["state"] for s in journey["steps"]], ["done"] * 7)
        self.assertEqual(journey["percent"], 100)

    def test_no_organisation_list_is_shown_to_students(self):
        """Students find placements themselves: DAMS never lists organisations for them."""
        make_org("Secret Listed Org Ltd")
        student = make_user(Role.STUDENT, username="s")
        self.as_user(student)
        from core.tests.utils import make_letter
        make_letter(student)
        for name in ("core:dashboard_student", "submissions:create", "submissions:mine", "documents:my_letter"):
            with self.subTest(page=name):
                self.assertNotContains(self.client.get(reverse(name)), "Secret Listed Org Ltd")
        self.assertEqual(self.client.get(reverse("organisations:list")).status_code, 403)
