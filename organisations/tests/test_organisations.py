from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import make_org, make_user
from organisations.models import Organisation


class OrganisationTests(TestCase):
    def setUp(self):
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.client.force_login(self.coordinator)

    def test_create_and_validate_phone(self):
        data = {"name": "New Co", "address": "Road 1", "county": "Nairobi", "contact_person": "P",
                "email": "p@example.com", "phone": "12345"}
        response = self.client.post(reverse("organisations:create"), data)
        self.assertIn("phone", response.context["form"].errors)
        data["phone"] = "+254712345678"
        response = self.client.post(reverse("organisations:create"), data)
        self.assertRedirects(response, reverse("organisations:list"))
        self.assertTrue(Organisation.objects.filter(name="New Co").exists())

    def test_cannot_delete_organisation_with_supervisors(self):
        org = make_org()
        make_user(Role.INDUSTRY_SUPERVISOR, username="isup", organisation=org)
        self.client.post(reverse("organisations:delete", args=[org.pk]))
        self.assertTrue(Organisation.objects.filter(pk=org.pk).exists())

    def test_delete_unused_organisation(self):
        org = make_org("Empty Co")
        self.client.post(reverse("organisations:delete", args=[org.pk]))
        self.assertFalse(Organisation.objects.filter(pk=org.pk).exists())

    def test_search_filter(self):
        make_org("Alpha Ltd")
        make_org("Beta Ltd")
        response = self.client.get(reverse("organisations:list"), {"q": "alpha"})
        self.assertEqual([o.name for o in response.context["object_list"]], ["Alpha Ltd"])
