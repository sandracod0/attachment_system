"""
Uploaded documents (introduction letters, acceptance letters, reports...).

Security notes:
- Files are stored under MEDIA_ROOT with a RANDOM name (see `random_upload_path`),
  so a user cannot guess another file's URL and cannot choose a dangerous name.
- There is no public URL to MEDIA_ROOT: downloads go through
  documents.views.download, which checks permissions first.
- Content checks (type, size, magic bytes) live in core/validators.py.
"""

import os
import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class DocumentType(models.TextChoices):
    INTRODUCTION_LETTER = "introduction_letter", "Introduction letter"
    ACCEPTANCE_LETTER = "acceptance_letter", "Acceptance letter"
    FINAL_REPORT = "final_report", "Final report"
    OTHER = "other", "Other"


class DocumentStatus(models.TextChoices):
    PENDING = "pending", "Pending verification"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


def random_upload_path(instance, filename):
    """documents/2026/12/3f2a...9c.pdf - the original name is kept only in the database."""
    ext = os.path.splitext(filename)[1].lower()
    now = timezone.now()
    return f"documents/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{ext}"


class Document(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="documents")
    # A document belongs to EITHER an application OR a placement (never both,
    # never neither) - enforced by the CheckConstraint below.
    application = models.ForeignKey(
        "applications.Application", on_delete=models.CASCADE, null=True, blank=True, related_name="documents"
    )
    placement = models.ForeignKey(
        "placements.Placement", on_delete=models.CASCADE, null=True, blank=True, related_name="documents"
    )
    document_type = models.CharField(max_length=30, choices=DocumentType.choices)
    file = models.FileField(upload_to=random_upload_path)
    original_name = models.CharField(max_length=255)
    status = models.CharField(
        max_length=20, choices=DocumentStatus.choices, default=DocumentStatus.PENDING, db_index=True
    )
    reviewer_comment = models.CharField(max_length=255, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    verified_at = models.DateTimeField(null=True, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-uploaded_at"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(application__isnull=False, placement__isnull=True)
                           | Q(application__isnull=True, placement__isnull=False)),
                name="document_linked_to_exactly_one",
            ),
        ]

    def __str__(self):
        return f"{self.get_document_type_display()}: {self.original_name}"

    @property
    def student(self):
        return self.application.student if self.application_id else self.placement.student

    @property
    def extension(self):
        return os.path.splitext(self.original_name)[1].lower().lstrip(".")

    @property
    def size_label(self):
        """Human-readable file size such as "248 KB", or "" if the file is missing."""
        try:
            size = self.file.size
        except (OSError, ValueError):
            return ""
        for unit in ("bytes", "KB", "MB"):
            if size < 1024 or unit == "MB":
                return f"{size:.0f} {unit}" if unit == "bytes" else f"{size:.1f} {unit}".replace(".0 ", " ")
            size /= 1024
