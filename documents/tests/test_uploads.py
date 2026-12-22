"""File-upload validation and protected downloads."""

import shutil
import tempfile

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Role
from core.tests.utils import (JPG_BYTES, PDF_BYTES, PNG_BYTES, docx_bytes, make_placement, make_submission,
                              make_user, upload)
from core.validators import MAX_UPLOAD_SIZE, validate_document_upload
from documents import services
from documents.models import Document, DocumentStatus
from placements.models import SupervisorAllocation

TEMP_MEDIA = tempfile.mkdtemp()
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class ValidatorTests(TestCase):
    def assertRejected(self, f):
        with self.assertRaises(ValidationError):
            validate_document_upload(f)

    def test_accepts_the_four_allowed_types(self):
        for f in [upload("a.pdf", PDF_BYTES, "application/pdf"), upload("b.png", PNG_BYTES, "image/png"),
                  upload("c.jpg", JPG_BYTES, "image/jpeg"), upload("d.JPEG", JPG_BYTES, "image/jpeg"),
                  upload("e.docx", docx_bytes(), DOCX)]:
            with self.subTest(name=f.name):
                validate_document_upload(f)  # does not raise

    def test_rejects_other_extensions(self):
        for name in ["virus.exe", "page.html", "script.js", "old.doc", "noextension"]:
            with self.subTest(name=name):
                self.assertRejected(upload(name, PDF_BYTES, "application/pdf"))

    def test_rejects_files_over_5_mb(self):
        big = upload("big.pdf", PDF_BYTES + b"0" * MAX_UPLOAD_SIZE, "application/pdf")
        self.assertRejected(big)

    def test_rejects_empty_file(self):
        self.assertRejected(upload("empty.pdf", b"", "application/pdf"))

    def test_rejects_disguised_content(self):
        # A Windows program renamed to .pdf, with a matching (fake) content type.
        self.assertRejected(upload("report.pdf", b"MZ\x90\x00" + b"\x00" * 50, "application/pdf"))
        # PNG bytes renamed to .jpg
        self.assertRejected(upload("photo.jpg", PNG_BYTES, "image/jpeg"))
        # A ZIP that is not a Word document
        self.assertRejected(upload("letter.docx", docx_bytes(include_document_xml=False), DOCX))

    def test_rejects_mismatched_browser_content_type(self):
        self.assertRejected(upload("a.pdf", PDF_BYTES, "text/html"))


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class UploadAndDownloadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.student = make_user(Role.STUDENT, username="stud")
        self.coordinator = make_user(Role.COORDINATOR, username="coord")
        self.placement = make_placement(self.student)
        self.client.force_login(self.student)

    def post_upload(self, f, doc_type="progress_report"):
        return self.client.post(reverse("documents:upload_placement", args=[self.placement.pk]),
                                {"document_type": doc_type, "file": f})

    def test_valid_upload_is_saved_with_a_random_name(self):
        self.post_upload(upload("My Letter.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        self.assertEqual(doc.original_name, "My_Letter.pdf")
        self.assertNotIn("Letter", doc.file.name)          # stored under a random name
        self.assertRegex(doc.file.name, r"^documents/\d{4}/\d{2}/[0-9a-f]{32}\.pdf$")
        self.assertEqual(doc.status, DocumentStatus.PENDING)

    def test_invalid_upload_is_not_saved(self):
        response = self.post_upload(upload("evil.exe", b"MZ", "application/octet-stream"))
        self.assertEqual(Document.objects.count(), 0)
        self.assertRedirects(response, reverse("placements:detail", args=[self.placement.pk]))

    def test_media_files_have_no_public_url(self):
        self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        self.assertEqual(self.client.get("/media/" + doc.file.name).status_code, 404)

    def test_download_permissions_for_each_role(self):
        self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        url = reverse("documents:download", args=[doc.pk])
        checks = {
            self.student: 200,
            self.coordinator: 200,
            make_user(Role.ADMIN, username="adm"): 404,
            make_user(Role.ACADEMIC_SUPERVISOR, username="acad"): 404,  # not allocated
        }
        for user, expected in checks.items():
            with self.subTest(role=user.role):
                self.client.force_login(user)
                self.assertEqual(self.client.get(url).status_code, expected)

    def test_allocated_supervisor_can_download_placement_documents(self):
        placement = self.placement
        acad = make_user(Role.ACADEMIC_SUPERVISOR, username="acad")
        doc = services.upload_document(owner=self.student, uploaded_file=upload("r.pdf", PDF_BYTES, "application/pdf"),
                                       document_type="final_report", placement=placement)
        url = reverse("documents:download", args=[doc.pk])
        self.client.force_login(acad)
        self.assertEqual(self.client.get(url).status_code, 404)
        SupervisorAllocation.objects.create(placement=placement, academic_supervisor=acad)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_coordinator_verifies_and_student_is_notified(self):
        self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        self.client.force_login(self.coordinator)
        self.client.post(reverse("documents:review", args=[doc.pk]), {"decision": "verified"})
        doc.refresh_from_db()
        self.assertEqual(doc.status, DocumentStatus.VERIFIED)
        self.assertTrue(self.student.notifications.filter(message__contains="verified").exists())

    def test_rejecting_needs_a_reason_and_verified_files_cannot_be_deleted(self):
        self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        with self.assertRaises(services.DocumentError):
            services.review_document(doc, coordinator=self.coordinator, decision="rejected", comment="")
        services.review_document(doc, coordinator=self.coordinator, decision="verified")
        with self.assertRaises(services.DocumentError):
            services.delete_document(doc, owner=self.student)

    def test_students_cannot_verify_documents(self):
        self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        response = self.client.post(reverse("documents:review", args=[doc.pk]), {"decision": "verified"})
        self.assertEqual(response.status_code, 403)

    def test_introduction_and_acceptance_letters_cannot_be_uploaded_here(self):
        for doc_type in ("introduction_letter", "acceptance_letter"):
            with self.subTest(doc_type=doc_type):
                self.post_upload(upload("a.pdf", PDF_BYTES, "application/pdf"), doc_type=doc_type)
        self.assertEqual(Document.objects.count(), 0)

    def test_allocated_supervisor_reviews_progress_reports_but_others_cannot(self):
        self.post_upload(upload("r.pdf", PDF_BYTES, "application/pdf"))
        doc = Document.objects.get()
        stranger = make_user(Role.ACADEMIC_SUPERVISOR, username="stranger")
        self.client.force_login(stranger)
        self.assertEqual(self.client.post(reverse("documents:review", args=[doc.pk]), {"decision": "verified"}).status_code, 404)
        acad = make_user(Role.ACADEMIC_SUPERVISOR, username="acad")
        SupervisorAllocation.objects.create(placement=self.placement, academic_supervisor=acad)
        self.client.force_login(acad)
        self.client.post(reverse("documents:review", args=[doc.pk]), {"decision": "verified"})
        doc.refresh_from_db()
        self.assertEqual(doc.status, DocumentStatus.VERIFIED)
        self.assertEqual(doc.verified_by, acad)

    def test_acceptance_letters_are_not_verified_or_deleted_on_their_own(self):
        sub = make_submission(self.student, status="submitted", name="Other Ltd")
        doc = Document.objects.create(owner=self.student, submission=sub, document_type="acceptance_letter",
                                      file=upload("a.pdf", PDF_BYTES, "application/pdf"), original_name="a.pdf")
        with self.assertRaises(services.DocumentError):
            services.review_document(doc, coordinator=self.coordinator, decision="verified")
        with self.assertRaises(services.DocumentError):
            services.delete_document(doc, owner=self.student)
