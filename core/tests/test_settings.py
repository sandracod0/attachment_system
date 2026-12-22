from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from applications import services as app_services
from core.models import SystemSettings
from core.tests.utils import make_letter, make_user


class SystemSettingsTests(TestCase):
    def test_single_row(self):
        a = SystemSettings.load()
        b = SystemSettings.load()
        a.save()
        self.assertEqual(SystemSettings.objects.count(), 1)
        self.assertEqual(a.pk, b.pk)

    def test_closing_submissions_blocks_the_upload_page(self):
        settings = SystemSettings.load()
        settings.submissions_open = False
        settings.save()
        student = make_user(Role.STUDENT, username="late")
        make_letter(student)
        with self.assertRaisesMessage(app_services.WorkflowError, "closed"):
            app_services.create_submission(None, student=student)

    def test_admin_edits_settings_and_change_is_audited(self):
        admin = make_user(Role.ADMIN, username="adm")
        self.client.force_login(admin)
        self.client.post(reverse("core:settings"), {
            "academic_year": "2027/2028", "logbook_grace_days": 5, "letter_valid_days": 90,
            "university_name": "Example University", "university_address": "P.O. Box 1, Town",
            "letter_office": "Attachment Office", "letter_signatory_name": "Dr. A. Example",
            "letter_signatory_title": "Coordinator", "letter_reference_prefix": "EU",
        })
        settings = SystemSettings.load()
        self.assertEqual(settings.academic_year, "2027/2028")
        self.assertEqual(settings.university_name, "Example University")
        self.assertFalse(settings.submissions_open)  # unchecked box
        self.assertTrue(admin.audit_logs.filter(action="SETTINGS_UPDATED").exists())
