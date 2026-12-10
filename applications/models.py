"""
Attachment applications.

Life cycle (enforced in applications/services.py, not here):

    draft --submit--> submitted --approve--> approved  (creates a Placement)
      ^                   |-------return---> returned --edit & resubmit--> submitted
      |                   '-------reject---> rejected  (final)
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from core.models import TimeStampedModel


class ApplicationStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    RETURNED = "returned", "Returned for changes"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"


class Application(TimeStampedModel):
    # PROTECT: a student or organisation with applications cannot be deleted,
    # which keeps the attachment history complete (accounts are deactivated instead).
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="applications",
        limit_choices_to={"role": "student"},
    )
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.PROTECT, related_name="applications"
    )
    proposed_start_date = models.DateField()
    proposed_end_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=ApplicationStatus.choices, default=ApplicationStatus.DRAFT, db_index=True
    )
    coordinator_comment = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="decided_applications",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            # The database itself refuses an end date that is not after the start date.
            models.CheckConstraint(
                condition=Q(proposed_end_date__gt=F("proposed_start_date")),
                name="application_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.student} → {self.organisation} ({self.get_status_display()})"

    @property
    def is_editable(self):
        """Only drafts and returned applications may be changed by the student."""
        return self.status in (ApplicationStatus.DRAFT, ApplicationStatus.RETURNED)

    @property
    def duration_weeks(self):
        return max(1, round((self.proposed_end_date - self.proposed_start_date).days / 7))
