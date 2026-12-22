"""Account business rules: creating users, resetting passwords, CSV import."""

from django.core import mail
from django.test import TestCase
from django.urls import reverse

from accounts import services
from accounts.models import Role, StudentProfile, User
from core.models import AuditLog
from core.tests.utils import make_org, make_programme, make_user


class CreateUserTests(TestCase):
    def setUp(self):
        self.admin = make_user(Role.ADMIN, username="boss")

    def test_create_student_with_profile_and_temporary_password(self):
        with self.captureOnCommitCallbacks(execute=True):
            user, pwd = services.create_user(
                created_by=self.admin, role=Role.STUDENT, username="s1", first_name="A",
                last_name="B", email="S1@Example.com",
                profile_data={"registration_number": "S13/1/22", "programme": make_programme(),
                              "year_of_study": 2, "phone": ""},
            )
        self.assertTrue(user.must_change_password)
        self.assertTrue(user.check_password(pwd))
        self.assertNotEqual(user.password, pwd)  # stored as a hash
        self.assertEqual(user.email, "s1@example.com")
        self.assertEqual(user.student_profile.registration_number, "S13/1/22")
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(AuditLog.objects.filter(action="USER_CREATED").exists())

    def test_admin_create_form_requires_role_specific_fields(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse("accounts:user_create"), {
            "first_name": "X", "last_name": "Y", "username": "xy", "email": "xy@example.com",
            "role": Role.INDUSTRY_SUPERVISOR,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("organisation", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="xy").exists())

    def test_coordinator_can_only_create_industry_supervisors(self):
        coordinator = make_user(Role.COORDINATOR, username="coord")
        self.client.force_login(coordinator)
        response = self.client.post(reverse("accounts:industry_supervisor_create"), {
            "first_name": "X", "last_name": "Y", "username": "sneaky", "email": "s@example.com",
            "role": Role.ADMIN,
        })
        self.assertIn("role", response.context["form"].errors)
        self.assertFalse(User.objects.filter(username="sneaky").exists())

        org = make_org()
        response = self.client.post(reverse("accounts:industry_supervisor_create"), {
            "first_name": "Ind", "last_name": "Sup", "username": "indsup", "email": "i@example.com",
            "role": Role.INDUSTRY_SUPERVISOR, "organisation": org.pk, "position": "Lead",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(User.objects.get(username="indsup").industry_profile.organisation == org)

    def test_admin_cannot_deactivate_self(self):
        with self.assertRaises(services.AccountError):
            services.set_active(target=self.admin, active=False, by=self.admin)

    def test_reset_password_forces_change(self):
        student = make_user(Role.STUDENT, username="forgetful")
        pwd = services.reset_password(target=student, by=self.admin)
        student.refresh_from_db()
        self.assertTrue(student.check_password(pwd))
        self.assertTrue(student.must_change_password)


class StudentImportTests(TestCase):
    def setUp(self):
        self.admin = make_user(Role.ADMIN, username="boss")
        make_programme()

    def row(self, reg, email, **extra):
        data = {"registration_number": reg, "first_name": "F", "last_name": "L", "email": email,
                "programme": "CS", "year_of_study": "3", "phone": ""}
        data.update(extra)
        return data

    def test_valid_rows_are_imported(self):
        result = services.import_students(
            [self.row("s13/1/22", "a@example.com"), self.row("S13/2/22", "b@example.com")], by=self.admin,
        )
        self.assertTrue(result.ok)
        self.assertEqual(StudentProfile.objects.count(), 2)
        self.assertTrue(User.objects.filter(username="s13-1-22").exists())

    def test_one_bad_row_means_nothing_is_imported(self):
        result = services.import_students([
            self.row("S13/1/22", "a@example.com"),
            self.row("S13/2/22", "not-an-email"),
            self.row("S13/1/22", "c@example.com"),  # duplicate registration number
        ], by=self.admin)
        self.assertFalse(result.ok)
        self.assertEqual(len(result.errors), 2)
        self.assertEqual(StudentProfile.objects.count(), 0)

    def test_upload_view_rejects_non_csv(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(self.admin)
        bad = SimpleUploadedFile("students.exe", b"MZ...", content_type="text/csv")
        response = self.client.post(reverse("accounts:student_import"), {"csv_file": bad})
        self.assertIn("csv_file", response.context["form"].errors)

    def test_upload_view_imports_csv(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(self.admin)
        content = (
            "registration_number,first_name,last_name,email,programme,year_of_study,phone\n"
            "S13/9/22,Jo,Doe,jo@example.com,CS,3,0712345678\n"
        ).encode("utf-8-sig")
        response = self.client.post(reverse("accounts:student_import"),
                                    {"csv_file": SimpleUploadedFile("s.csv", content, content_type="text/csv")})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(StudentProfile.objects.filter(registration_number="S13/9/22").exists())


class OwnProfileTests(TestCase):
    def test_student_edits_only_own_contact_details(self):
        a = make_user(Role.STUDENT, username="alice")
        make_user(Role.STUDENT, username="bob")
        self.client.force_login(a)
        response = self.client.post(reverse("accounts:profile_edit"),
                                    {"email": "bob@example.com", "phone": "0712345678"})
        self.assertIn("email", response.context["form"].errors)  # cannot take Bob's email
        self.client.post(reverse("accounts:profile_edit"), {"email": "alice2@example.com", "phone": "0712345678"})
        a.refresh_from_db()
        self.assertEqual(a.email, "alice2@example.com")
        self.assertEqual(a.student_profile.phone, "0712345678")
