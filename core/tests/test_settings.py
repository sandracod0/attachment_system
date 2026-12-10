from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from applications import services as app_services
from core.models import SystemSettings
from core.tests.utils import make_application, make_user


class SystemSettingsTests(TestCase):
    def test_single_row(self):
        a = SystemSettings.load()
        b = SystemSettings.load()
        a.save()
        self.assertEqual(SystemSettings.objects.count(), 1)
        self.assertEqual(a.pk, b.pk)

    def test_closing_applications_blocks_submission(self):
        settings = SystemSettings.load()
        settings.applications_open = False
        settings.save()
        student = make_user(Role.STUDENT, username="late")
        with self.assertRaises(app_services.WorkflowError):
            app_services.submit_application(make_application(student), student=student)

    def test_admin_edits_settings_and_change_is_audited(self):
        admin = make_user(Role.ADMIN, username="adm")
        self.client.force_login(admin)
        self.client.post(reverse("core:settings"), {"academic_year": "2027/2028", "logbook_grace_days": 5})
        settings = SystemSettings.load()
        self.assertEqual(settings.academic_year, "2027/2028")
        self.assertFalse(settings.applications_open)  # unchecked box
        self.assertTrue(admin.audit_logs.filter(action="SETTINGS_UPDATED").exists())
