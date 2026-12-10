"""
Object-level access: one student must never reach another student's records,
even by typing the URL. Every attempt must return 404 (or 403).
"""

import shutil
import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import PDF_BYTES, make_application, make_placement, make_user, upload
from documents.models import Document

TEMP_MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class StudentIsolationTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.alice = make_user(Role.STUDENT, username="alice")
        self.bob = make_user(Role.STUDENT, username="bob")
        self.alice_app = make_application(self.alice)
        self.alice_placement = make_placement(self.alice)
        self.alice_doc = Document.objects.create(
            owner=self.alice, application=self.alice_app, document_type="other",
            file=upload("a.pdf", PDF_BYTES, "application/pdf"), original_name="a.pdf",
        )
        self.client.force_login(self.bob)

    def test_bob_cannot_open_alices_records(self):
        urls = [
            reverse("applications:detail", args=[self.alice_app.pk]),
            reverse("applications:edit", args=[self.alice_app.pk]),
            reverse("placements:detail", args=[self.alice_placement.pk]),
            reverse("documents:download", args=[self.alice_doc.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_bob_cannot_change_alices_records(self):
        posts = [
            reverse("applications:submit", args=[self.alice_app.pk]),
            reverse("applications:delete", args=[self.alice_app.pk]),
            reverse("documents:delete", args=[self.alice_doc.pk]),
            reverse("documents:upload_application", args=[self.alice_app.pk]),
            reverse("documents:upload_placement", args=[self.alice_placement.pk]),
        ]
        for url in posts:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)
        self.alice_app.refresh_from_db()
        self.assertEqual(self.alice_app.status, "draft")
        self.assertTrue(Document.objects.filter(pk=self.alice_doc.pk).exists())

    def test_bob_only_lists_his_own_applications(self):
        make_application(self.bob)
        response = self.client.get(reverse("applications:mine"))
        self.assertEqual([a.student for a in response.context["object_list"]], [self.bob])

    def test_alice_can_open_her_own_records(self):
        self.client.force_login(self.alice)
        self.assertEqual(self.client.get(reverse("applications:detail", args=[self.alice_app.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("placements:detail", args=[self.alice_placement.pk])).status_code, 200)
        response = self.client.get(reverse("documents:download", args=[self.alice_doc.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
