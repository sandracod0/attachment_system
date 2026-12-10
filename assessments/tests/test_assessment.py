"""Assessment total calculation, validation, locking and access."""

from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from assessments import services
from assessments.models import Assessment, AssessmentCriterion, AssessorType
from core.models import AuditLog
from core.tests.utils import make_supervised_placement, make_user


class AssessmentTests(TestCase):
    def setUp(self):
        # Use our own criteria so the tests do not depend on the placeholders.
        AssessmentCriterion.objects.update(is_active=False)
        self.c1 = AssessmentCriterion.objects.create(name="Skill", max_marks=40, assessor_type=AssessorType.ACADEMIC)
        self.c2 = AssessmentCriterion.objects.create(name="Report", max_marks=60, assessor_type=AssessorType.ACADEMIC)
        AssessmentCriterion.objects.create(name="Punctuality", max_marks=50, assessor_type=AssessorType.INDUSTRY)
        self.placement, self.academic, self.industry = make_supervised_placement()
        self.assessment = services.get_or_start(self.placement, self.academic)

    def save(self, scores, submit=False, assessor=None):
        return services.save_assessment(self.assessment, assessor=assessor or self.academic,
                                        scores=scores, submit=submit)

    def test_calculate_total(self):
        self.assertEqual(services.calculate_total([Decimal("12.5"), 30, "7"]), Decimal("49.5"))
        self.assertEqual(services.calculate_total([]), 0)

    def test_total_is_calculated_from_scores(self):
        a = self.save({self.c1.pk: "35.5", self.c2.pk: 50}, submit=True)
        self.assertEqual(a.total, Decimal("85.5"))
        self.assertEqual(a.total, a.calculate_total())
        self.assertEqual(a.max_total, 100)

    def test_scores_must_be_within_limits(self):
        for bad in (41, -1, "abc"):
            with self.subTest(score=bad), self.assertRaises(services.AssessmentError):
                self.save({self.c1.pk: bad})

    def test_submit_requires_every_criterion(self):
        with self.assertRaises(services.AssessmentError):
            self.save({self.c1.pk: 30}, submit=True)
        self.save({self.c1.pk: 30})  # a partial draft is fine
        self.assessment.refresh_from_db()
        self.assertFalse(self.assessment.is_submitted)

    def test_locked_after_submission(self):
        self.save({self.c1.pk: 30, self.c2.pk: 40}, submit=True)
        with self.assertRaises(services.AssessmentError):
            self.save({self.c1.pk: 40, self.c2.pk: 60})
        self.assessment.refresh_from_db()
        self.assertEqual(self.assessment.total, 70)
        self.assertTrue(AuditLog.objects.filter(action="ASSESSMENT_SUBMITTED").exists())
        self.assertTrue(self.placement.student.notifications.filter(message__contains="assessment").exists())

    def test_one_assessment_per_assessor_per_placement(self):
        self.assertEqual(services.get_or_start(self.placement, self.academic), self.assessment)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Assessment.objects.create(placement=self.placement, assessor=self.academic,
                                      assessor_type=AssessorType.ACADEMIC)

    def test_assessor_type_follows_the_allocation(self):
        self.assertEqual(services.assessor_type_for(self.academic, self.placement), AssessorType.ACADEMIC)
        self.assertEqual(services.assessor_type_for(self.industry, self.placement), AssessorType.INDUSTRY)
        stranger = make_user(Role.ACADEMIC_SUPERVISOR, username="stranger")
        with self.assertRaises(services.AssessmentError):
            services.get_or_start(self.placement, stranger)

    def test_industry_supervisor_gets_industry_criteria_only(self):
        industry_assessment = services.get_or_start(self.placement, self.industry)
        with self.assertRaises(services.AssessmentError):
            services.save_assessment(industry_assessment, assessor=self.industry, scores={self.c1.pk: 10})

    def test_someone_else_cannot_edit(self):
        with self.assertRaises(services.AssessmentError):
            self.save({self.c1.pk: 10}, assessor=self.industry)

    def test_assessment_page(self):
        url = reverse("assessments:assess", args=[self.placement.pk])
        self.client.force_login(self.academic)
        self.client.post(url, {f"criterion_{self.c1.pk}": "20", f"criterion_{self.c2.pk}": "30",
                               "comments": "Good", "submit": "1"})
        self.assessment.refresh_from_db()
        self.assertTrue(self.assessment.is_submitted)
        response = self.client.get(url)
        self.assertTemplateUsed(response, "assessments/assessment_view.html")  # read-only once locked
        # Other users cannot open this assessment page.
        for user in (self.placement.student, make_user(Role.COORDINATOR, username="coord")):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(make_user(Role.ACADEMIC_SUPERVISOR, username="other"))
        self.assertEqual(self.client.get(url).status_code, 404)


class CriteriaTests(TestCase):
    def test_placeholder_criteria_are_seeded_and_marked(self):
        placeholders = AssessmentCriterion.objects.filter(name__contains="[placeholder]")
        self.assertTrue(placeholders.filter(assessor_type=AssessorType.ACADEMIC).exists())
        self.assertTrue(placeholders.filter(assessor_type=AssessorType.INDUSTRY).exists())
        self.assertTrue(all("replace with department criteria" in c.description for c in placeholders))

    def test_only_admin_manages_criteria(self):
        url = reverse("assessments:criteria")
        for role in Role.values:
            self.client.force_login(make_user(role, username=f"u-{role}"))
            with self.subTest(role=role):
                self.assertEqual(self.client.get(url).status_code, 200 if role == Role.ADMIN else 403)

    def test_used_criterion_cannot_change_its_maximum(self):
        placement, academic, _ = make_supervised_placement()
        criterion = services.active_criteria(AssessorType.ACADEMIC).first()
        services.save_assessment(services.get_or_start(placement, academic), assessor=academic,
                                 scores={criterion.pk: 1})
        self.client.force_login(make_user(Role.ADMIN, username="adm"))
        self.client.post(reverse("assessments:criterion_edit", args=[criterion.pk]), {
            "name": "Renamed", "description": "", "max_marks": 999, "assessor_type": AssessorType.INDUSTRY,
            "order": 1, "is_active": "on"})
        criterion.refresh_from_db()
        self.assertEqual(criterion.name, "Renamed")
        self.assertNotEqual(criterion.max_marks, 999)
        self.assertEqual(criterion.assessor_type, AssessorType.ACADEMIC)
