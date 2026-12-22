"""Official introduction letters: issuing, the PDF, revoking and who may see them."""

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from core.models import AuditLog, SystemSettings
from core.tests.utils import make_letter, make_placement, make_user
from documents import letters
from documents.models import IntroductionLetter


class LetterServiceTests(TestCase):
    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")

    def test_letter_copies_details_from_the_student_record(self):
        letter, created = letters.issue_letter(self.student, by=self.student)
        profile = self.student.student_profile
        self.assertTrue(created)
        self.assertEqual(letter.student_name, self.student.get_full_name())
        self.assertEqual(letter.registration_number, profile.registration_number)
        self.assertEqual(letter.programme_name, profile.programme.name)
        self.assertEqual(letter.department_name, profile.programme.department.name)
        self.assertEqual(letter.year_of_study, profile.year_of_study)
        self.assertRegex(letter.reference_number, r"^DAMS/IL/\d{4}/\d{5}$")
        self.assertTrue(letter.is_valid)

    def test_letter_does_not_change_when_the_profile_changes(self):
        letter = make_letter(self.student)
        profile = self.student.student_profile
        profile.year_of_study = 4
        profile.save()
        letter.refresh_from_db()
        self.assertEqual(letter.year_of_study, 3)

    def test_generating_again_returns_the_same_valid_letter(self):
        first = make_letter(self.student)
        second, created = letters.issue_letter(self.student, by=self.student)
        self.assertFalse(created)
        self.assertEqual(first, second)
        self.assertEqual(IntroductionLetter.objects.count(), 1)

    def test_revoke_needs_a_reason_then_a_new_letter_can_be_issued(self):
        letter = make_letter(self.student)
        with self.assertRaises(letters.LetterError):
            letters.revoke_letter(letter, by=self.coordinator, reason=" ")
        letters.revoke_letter(letter, by=self.coordinator, reason="Wrong programme on record")
        letter.refresh_from_db()
        self.assertTrue(letter.is_revoked)
        self.assertTrue(self.student.notifications.filter(message__contains="revoked").exists())
        new, created = letters.issue_letter(self.student, by=self.student)
        self.assertTrue(created)
        self.assertNotEqual(new.reference_number, letter.reference_number)

    def test_only_the_coordinator_revokes(self):
        letter = make_letter(self.student)
        with self.assertRaises(letters.LetterError):
            letters.revoke_letter(letter, by=self.student, reason="x")

    def test_students_with_a_placement_do_not_get_new_letters(self):
        make_placement(self.student)
        with self.assertRaises(letters.LetterError):
            letters.issue_letter(self.student, by=self.student)

    def test_a_student_cannot_issue_a_letter_for_someone_else(self):
        other = make_user(Role.STUDENT, username="other")
        with self.assertRaises(letters.LetterError):
            letters.issue_letter(other, by=self.student)

    def test_coordinator_issues_on_behalf_and_student_is_notified(self):
        letter, _ = letters.issue_letter(self.student, by=self.coordinator)
        self.assertEqual(letter.issued_by, self.coordinator)
        self.assertTrue(self.student.notifications.filter(message__contains=letter.reference_number).exists())

    def test_reference_prefix_comes_from_settings(self):
        config = SystemSettings.load()
        config.letter_reference_prefix = "EGU"
        config.save()
        self.assertTrue(make_letter(self.student).reference_number.startswith("EGU/IL/"))


class LetterPdfTests(TestCase):
    def test_pdf_is_built_and_names_with_markup_characters_do_not_break_it(self):
        student = make_user(Role.STUDENT, username="stud")
        student.first_name = "Amina <b>&"  # ReportLab would read unescaped < and & as markup
        student.save()
        letter = make_letter(student)
        pdf = letters.build_pdf(letter)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.assertIn(letter.reference_number.encode(), pdf)  # in the document title


class LetterViewTests(TestCase):
    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")

    def test_student_generates_and_downloads(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("documents:my_letter")).status_code, 200)
        self.client.post(reverse("documents:my_letter"))
        letter = IntroductionLetter.objects.get(student=self.student)
        response = self.client.get(reverse("documents:letter_download", args=[letter.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment;", response["Content-Disposition"])
        letter.refresh_from_db()
        self.assertEqual(letter.download_count, 1)
        self.assertTrue(AuditLog.objects.filter(action="LETTER_DOWNLOADED").exists())

    def test_revoked_letter_cannot_be_downloaded_by_the_student(self):
        letter = make_letter(self.student)
        letters.revoke_letter(letter, by=self.coordinator, reason="Error")
        self.client.force_login(self.student)
        response = self.client.get(reverse("documents:letter_download", args=[letter.pk]))
        self.assertRedirects(response, reverse("documents:my_letter"))

    def test_who_can_download_a_letter(self):
        letter = make_letter(self.student)
        url = reverse("documents:letter_download", args=[letter.pk])
        for user, expected in [(self.coordinator, 200), (make_user(Role.STUDENT, username="s2"), 404),
                               (make_user(Role.ADMIN, username="adm"), 404),
                               (make_user(Role.ACADEMIC_SUPERVISOR, username="acad"), 404)]:
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(url).status_code, expected)

    def test_coordinator_issues_and_revokes_from_the_register(self):
        self.client.force_login(self.coordinator)
        reg = self.student.student_profile.registration_number
        self.client.post(reverse("documents:letter_issue"), {"registration_number": reg.lower()})
        letter = IntroductionLetter.objects.get(student=self.student)
        self.client.post(reverse("documents:letter_revoke", args=[letter.pk]), {"reason": "Duplicate"})
        letter.refresh_from_db()
        self.assertTrue(letter.is_revoked)
        response = self.client.get(reverse("documents:letter_list"), {"state": "revoked"})
        self.assertEqual(list(response.context["object_list"]), [letter])
