"""Supervisor allocation, allocation history and supervisor access."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_org, make_placement, make_user
from placements import services
from placements.models import SupervisorAllocation


class AllocationTests(TestCase):
    def setUp(self):
        self.org = make_org("Host Ltd")
        self.student = make_user(Role.STUDENT, username="stud")
        self.placement = make_placement(self.student, self.org)
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.acad1 = make_user(Role.ACADEMIC_SUPERVISOR, username="acad1")
        self.acad2 = make_user(Role.ACADEMIC_SUPERVISOR, username="acad2")
        self.ind = make_user(Role.INDUSTRY_SUPERVISOR, username="ind", organisation=self.org)

    def allocate(self, academic, industry=None):
        return services.allocate_supervisors(self.placement, academic_supervisor=academic,
                                             industry_supervisor=industry, by=self.coordinator)

    def test_reallocation_keeps_history(self):
        self.allocate(self.acad1, self.ind)
        self.allocate(self.acad2, self.ind)
        rows = SupervisorAllocation.objects.filter(placement=self.placement)
        self.assertEqual(rows.count(), 2)
        self.assertEqual(rows.filter(is_active=True).count(), 1)
        self.assertEqual(self.placement.active_allocation.academic_supervisor, self.acad2)

    def test_everyone_involved_is_notified(self):
        self.allocate(self.acad1, self.ind)
        for user in (self.student, self.acad1, self.ind):
            self.assertTrue(user.notifications.exists(), user.username)
        self.allocate(self.acad2, self.ind)
        self.assertTrue(self.acad1.notifications.filter(message__contains="no longer").exists())

    def test_industry_supervisor_must_belong_to_the_organisation(self):
        outsider = make_user(Role.INDUSTRY_SUPERVISOR, username="outsider")  # different org
        with self.assertRaises(services.PlacementError):
            self.allocate(self.acad1, outsider)

    def test_roles_are_checked(self):
        with self.assertRaises(services.PlacementError):
            self.allocate(self.student)

    def test_supervisor_sees_only_allocated_placements(self):
        other_placement = make_placement(make_user(Role.STUDENT, username="other"))
        self.allocate(self.acad1, self.ind)
        for user in (self.acad1, self.ind):
            self.client.force_login(user)
            with self.subTest(user=user.username):
                self.assertEqual(self.client.get(reverse("placements:detail", args=[self.placement.pk])).status_code, 200)
                self.assertEqual(self.client.get(reverse("placements:detail", args=[other_placement.pk])).status_code, 404)
                response = self.client.get(reverse("core:dashboard"), follow=True)
                self.assertEqual(list(response.context["placements"]), [self.placement])

    def test_replaced_supervisor_loses_access(self):
        self.allocate(self.acad1)
        self.allocate(self.acad2)
        self.client.force_login(self.acad1)
        self.assertEqual(self.client.get(reverse("placements:detail", args=[self.placement.pk])).status_code, 404)

    def test_allocation_through_the_website(self):
        self.client.force_login(self.coordinator)
        self.client.post(reverse("placements:allocate", args=[self.placement.pk]),
                         {"academic_supervisor": self.acad1.pk, "industry_supervisor": self.ind.pk})
        self.assertEqual(self.placement.active_allocation.industry_supervisor, self.ind)

    def test_supervisors_cannot_allocate(self):
        self.client.force_login(self.acad1)
        response = self.client.post(reverse("placements:allocate", args=[self.placement.pk]),
                                    {"academic_supervisor": self.acad1.pk})
        self.assertEqual(response.status_code, 403)
