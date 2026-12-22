"""
Placements and supervisor allocations.

- Placement: created automatically when the coordinator approves a student's
  placement submission (one-to-one with that submission). From then on the
  attachment is managed here: supervisors, logbooks, documents, assessment.
  The coordinator may adjust the confirmed dates and later mark it completed.
- SupervisorAllocation: who supervises a placement. Re-allocating does not
  overwrite the old row; it sets is_active=False on it and adds a new row,
  so the full allocation history is kept.
"""

from django.conf import settings
from django.db import models
from django.db.models import F, Q

from core.models import TimeStampedModel


class PlacementStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    COMPLETED = "completed", "Completed"


class Placement(TimeStampedModel):
    submission = models.OneToOneField(
        "applications.PlacementSubmission", on_delete=models.PROTECT, related_name="placement"
    )
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=PlacementStatus.choices, default=PlacementStatus.ACTIVE, db_index=True
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="confirmed_placements",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gt=F("start_date")), name="placement_end_after_start"
            ),
        ]

    def __str__(self):
        return f"{self.student} at {self.organisation}"

    # Shortcuts so templates can write placement.student / placement.organisation
    @property
    def student(self):
        return self.submission.student

    @property
    def organisation(self):
        return self.submission.organisation

    @property
    def organisation_name(self):
        """The name exactly as the student entered it from the acceptance letter."""
        return self.submission.organisation_name

    @property
    def active_allocation(self):
        """The current SupervisorAllocation, or None if not yet allocated."""
        return self.allocations.filter(is_active=True).select_related(
            "academic_supervisor", "industry_supervisor"
        ).first()

    @property
    def duration_weeks(self):
        return max(1, round((self.end_date - self.start_date).days / 7))


class SupervisorAllocation(models.Model):
    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="allocations")
    academic_supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="academic_allocations",
        limit_choices_to={"role": "academic_supervisor"},
    )
    # Optional: the workplace supervisor may be registered later.
    industry_supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="industry_allocations",
        null=True, blank=True, limit_choices_to={"role": "industry_supervisor"},
    )
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    allocated_at = models.DateTimeField(auto_now_add=True)
    # Only one row per placement is active. This is enforced in
    # placements/services.py inside a transaction, because MySQL does not
    # support "unique only where is_active is true" (partial) constraints.
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["-allocated_at"]

    def __str__(self):
        state = "active" if self.is_active else "ended"
        return f"{self.placement}: {self.academic_supervisor} / {self.industry_supervisor or '—'} ({state})"


class SupervisionActivity(models.Model):
    """
    A supervision activity recorded by one of the placement's supervisors:
    a workplace visit, an online meeting or a phone call, with notes.
    The coordinator uses these records to monitor supervisors.
    """

    class Kind(models.TextChoices):
        PHYSICAL_VISIT = "physical_visit", "Workplace visit"
        VIRTUAL_MEETING = "virtual_meeting", "Online meeting"
        PHONE_CALL = "phone_call", "Phone call"
        OTHER = "other", "Other"

    placement = models.ForeignKey(Placement, on_delete=models.CASCADE, related_name="supervision_activities")
    supervisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                   related_name="supervision_activities")
    activity_date = models.DateField()
    kind = models.CharField("type of activity", max_length=20, choices=Kind.choices)
    notes = models.TextField(help_text="What was discussed or observed, and any follow-up needed.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-activity_date", "-created_at"]
        verbose_name_plural = "supervision activities"

    def __str__(self):
        return f"{self.get_kind_display()} on {self.activity_date:%d %b %Y} - {self.placement.student}"
