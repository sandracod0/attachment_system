"""Departments and programmes (system administrator)."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Department, Programme, Role
from core.tests.utils import make_programme, make_user


class AcademicsTests(TestCase):
    def setUp(self):
        self.admin = make_user(Role.ADMIN, username="adm")
        self.client.force_login(self.admin)

    def test_admin_adds_department_and_programme(self):
        self.client.post(reverse("accounts:department_create"), {"name": "Mathematics", "code": "math"})
        dept = Department.objects.get(code="MATH")
        self.client.post(reverse("accounts:programme_create"),
                         {"name": "BSc Statistics", "code": "bsc-st", "department": dept.pk, "is_active": "on"})
        self.assertTrue(Programme.objects.filter(code="BSC-ST", department=dept).exists())
        self.assertContains(self.client.get(reverse("accounts:academics")), "BSc Statistics")

    def test_programme_with_students_cannot_be_deleted(self):
        make_user(Role.STUDENT, username="stud")
        programme = make_programme()
        self.client.post(reverse("accounts:academic_delete", args=["programme", programme.pk]))
        self.assertTrue(Programme.objects.filter(pk=programme.pk).exists())
        self.client.post(reverse("accounts:academic_delete", args=["department", programme.department.pk]))
        self.assertTrue(Department.objects.filter(pk=programme.department.pk).exists())

    def test_unused_programme_can_be_deleted(self):
        programme = make_programme(code="X", name="Unused")
        self.client.post(reverse("accounts:academic_delete", args=["programme", programme.pk]))
        self.assertFalse(Programme.objects.filter(pk=programme.pk).exists())

    def test_switched_off_programmes_are_not_offered_for_new_students(self):
        from accounts.forms import UserCreateForm
        make_programme(code="OFF", name="Old programme")
        Programme.objects.filter(code="OFF").update(is_active=False)
        self.assertFalse(UserCreateForm().fields["programme"].queryset.filter(code="OFF").exists())

    def test_coordinator_cannot_manage_programmes(self):
        self.client.force_login(make_user(Role.COORDINATOR, username="coord"))
        self.assertEqual(self.client.get(reverse("accounts:academics")).status_code, 403)
