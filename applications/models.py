"""
Placement submissions.

Students find their own attachment: DAMS has no list of organisations to
apply to. Once an organisation accepts a student, the student submits the
placement here: the organisation's details as written on the acceptance
letter, plus the letter itself (stored as a Document of type
"acceptance letter", linked to this submission).

The attachment coordinator verifies the submission. Life cycle (enforced in
applications/services.py, not here):

    submitted --start verification--> under_verification
        |                                   |--approve-------------> approved (creates the Placement)
        |-----(decision straight away)------|--reject--------------> rejected (final)
                                            '--request resubmission-> resubmission_required
    resubmission_required --student corrects and resubmits--> submitted

(The Django app is still called "applications" because renaming an app
would rename every database table; the model itself was renamed.)
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from core.models import TimeStampedModel


class SubmissionStatus(models.TextChoices):
    SUBMITTED = "submitted", "Placement letter submitted"
    UNDER_VERIFICATION = "under_verification", "Under verification"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    RESUBMISSION_REQUIRED = "resubmission_required", "Resubmission required"


# Statuses in which the student is still waiting for, or already has, a decision in their favour.
OPEN_STATUSES = (
    SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION,
    SubmissionStatus.RESUBMISSION_REQUIRED, SubmissionStatus.APPROVED,
)


class PlacementSubmission(TimeStampedModel):
    # PROTECT: a student with submissions cannot be deleted, which keeps the
    # attachment history complete (accounts are deactivated instead).
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="placement_submissions",
        limit_choices_to={"role": "student"},
    )
    # The introduction letter the student used to look for this placement.
    introduction_letter = models.ForeignKey(
        "documents.IntroductionLetter", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="submissions",
    )

    # Details exactly as they appear on the organisation's acceptance letter
    organisation_name = models.CharField("organisation / institution name", max_length=200)
    organisation_address = models.CharField(max_length=255, help_text="Physical or postal address, including the town.")
    organisation_email = models.EmailField(blank=True, help_text="Optional. Helps your supervisor contact the organisation.")
    organisation_phone = models.CharField(max_length=20, blank=True, help_text="Optional.")
    department = models.CharField(max_length=150, help_text="The department or section you will work in.")
    position = models.CharField("position or area of placement", max_length=150, blank=True,
                                help_text="Optional, e.g. ICT support intern.")
    start_date = models.DateField("attachment start date")
    end_date = models.DateField("attachment end date")

    status = models.CharField(
        max_length=30, choices=SubmissionStatus.choices, default=SubmissionStatus.SUBMITTED, db_index=True
    )
    coordinator_comment = models.TextField(blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    verification_started_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="decided_submissions",
    )
    # Set when the submission is approved: the university's internal record of
    # the host organisation (used for industry supervisors and reports).
    # Students never choose from these records.
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.PROTECT, null=True, blank=True,
        related_name="submissions",
    )

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            # The database itself refuses an end date that is not after the start date.
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")), name="submission_end_after_start",
            ),
        ]

    def __str__(self):
        return f"{self.student} → {self.organisation_name} ({self.get_status_display()})"

    @property
    def is_editable(self):
        """The student may change the details only when asked to resubmit."""
        return self.status == SubmissionStatus.RESUBMISSION_REQUIRED

    @property
    def awaiting_decision(self):
        return self.status in (SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION)

    @property
    def duration_weeks(self):
        return max(1, round((self.end_date - self.start_date).days / 7))

    @property
    def acceptance_letter(self):
        """The most recently uploaded acceptance letter for this submission."""
        return self.documents.filter(document_type="acceptance_letter").order_by("-uploaded_at").first()
