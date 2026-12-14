"""Kenyan phone numbers: every common spelling is accepted and stored as 0XXXXXXXXX."""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.phone import normalize_kenyan_phone
from core.tests.utils import make_user
from organisations.models import Organisation


class NormalizePhoneTests(TestCase):
    def test_accepted_formats(self):
        cases = {
            "0712345678": "0712345678",
            "0103123811": "0103123811",          # 01.. mobile numbers (the user's example)
            "0110 123 456": "0110123456",
            "0712-345-678": "0712345678",
            "+254712345678": "0712345678",
            "+254 103 123 811": "0103123811",
            "254712345678": "0712345678",
            "(020) 234 5678": "0202345678",      # Nairobi landline
            "051 221 0000": "0512210000",        # Nakuru landline
            "  0712345678  ": "0712345678",
            "": "",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(normalize_kenyan_phone(raw), expected)

    def test_rejected_formats(self):
        for raw in ["12345", "071234567", "07123456789", "0012345678", "+1 202 555 0100", "07l2345678", "phone"]:
            with self.subTest(raw=raw), self.assertRaises(ValidationError):
                normalize_kenyan_phone(raw)


class PhoneInFormsTests(TestCase):
    def test_organisation_form_accepts_spaced_01_number_and_stores_it_tidily(self):
        self.client.force_login(make_user(Role.COORDINATOR, username="coord"))
        self.client.post(reverse("organisations:create"), {
            "name": "Spaced Co", "address": "Road 1", "county": "Nairobi", "contact_person": "P",
            "email": "p@example.com", "phone": "0103 123 811"})
        self.assertEqual(Organisation.objects.get(name="Spaced Co").phone, "0103123811")

    def test_own_profile_accepts_international_format(self):
        student = make_user(Role.STUDENT, username="stud")
        self.client.force_login(student)
        self.client.post(reverse("accounts:profile_edit"), {"email": "stud@example.com", "phone": "+254 110 123 456"})
        student.student_profile.refresh_from_db()
        self.assertEqual(student.student_profile.phone, "0110123456")

    def test_error_message_mentions_01_numbers(self):
        self.client.force_login(make_user(Role.COORDINATOR, username="coord"))
        response = self.client.post(reverse("organisations:create"), {
            "name": "Bad Co", "address": "Road 1", "county": "Nairobi", "contact_person": "P",
            "email": "p@example.com", "phone": "12345"})
        self.assertIn("0110 123 456", response.context["form"].errors["phone"][0])
