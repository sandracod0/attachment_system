"""Supervision activities recorded by supervisors."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role
from core.tests.utils import make_supervised_placement, make_user
from placements.models import SupervisionActivity


class SupervisionTests(TestCase):
    def setUp(self):
        self.placement, self.academic, self.industry = make_supervised_placement("stud")

    def data(self, **extra):
        return {"activity_date": timezone.localdate().isoformat(), "kind": "physical_visit",
                "notes": "Met the student and the manager.", **extra}

    def test_allocated_supervisor_records_from_the_placement_page(self):
        self.client.force_login(self.academic)
        self.client.post(reverse("placements:supervision_add", args=[self.placement.pk]), self.data())
        activity = SupervisionActivity.objects.get()
        self.assertEqual(activity.supervisor, self.academic)
        self.assertTrue(self.placement.student.notifications.filter(message__contains="Workplace visit").exists())
        self.assertContains(self.client.get(reverse("placements:detail", args=[self.placement.pk])),
                            "Met the student and the manager.")

    def test_supervision_log_page(self):
        self.client.force_login(self.industry)
        self.client.post(reverse("placements:supervision_log"), self.data(placement=self.placement.pk, kind="phone_call"))
        self.assertEqual(SupervisionActivity.objects.get().kind, "phone_call")

    def test_future_dates_are_refused(self):
        self.client.force_login(self.academic)
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.client.post(reverse("placements:supervision_add", args=[self.placement.pk]), self.data(activity_date=tomorrow))
        self.assertFalse(SupervisionActivity.objects.exists())

    def test_other_supervisors_cannot_record(self):
        stranger = make_user(Role.ACADEMIC_SUPERVISOR, username="stranger")
        self.client.force_login(stranger)
        response = self.client.post(reverse("placements:supervision_add", args=[self.placement.pk]), self.data())
        self.assertEqual(response.status_code, 404)
        response = self.client.post(reverse("placements:supervision_log"), self.data(placement=self.placement.pk))
        self.assertIn("placement", response.context["form"].errors)
        self.assertFalse(SupervisionActivity.objects.exists())
