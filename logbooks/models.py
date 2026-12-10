"""
Weekly electronic logbook.

Life cycle (enforced in logbooks/services.py):

    draft --submit--> submitted --approve--> approved (locked forever)
                          '------return----> returned --edit & resubmit--> submitted
"""

from datetime import timedelta

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from core.models import TimeStampedModel


class EntryStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    SUBMITTED = "submitted", "Submitted"
    APPROVED = "approved", "Approved"
    RETURNED = "returned", "Returned for changes"


class LogbookEntry(TimeStampedModel):
    placement = models.ForeignKey("placements.Placement", on_delete=models.CASCADE, related_name="logbook_entries")
    week_number = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    activities = models.TextField(help_text="What did you do this week?")
    skills_gained = models.TextField(help_text="What did you learn or practise?")
    challenges = models.TextField(blank=True, help_text="Any problems you faced and how you handled them.")
    status = models.CharField(max_length=20, choices=EntryStatus.choices, default=EntryStatus.DRAFT, db_index=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["placement", "week_number"]
        verbose_name_plural = "logbook entries"
        constraints = [
            # One entry per week per placement - checked by the database itself.
            models.UniqueConstraint(fields=["placement", "week_number"], name="one_entry_per_week"),
        ]

    def __str__(self):
        return f"Week {self.week_number} - {self.placement.student}"

    @property
    def week_start(self):
        return self.placement.start_date + timedelta(weeks=self.week_number - 1)

    @property
    def week_end(self):
        return self.week_start + timedelta(days=6)

    @property
    def is_locked(self):
        """Approved entries can never be changed."""
        return self.status == EntryStatus.APPROVED

    @property
    def is_editable(self):
        return self.status in (EntryStatus.DRAFT, EntryStatus.RETURNED)


class Feedback(models.Model):
    """A supervisor's comment on one logbook entry."""

    entry = models.ForeignKey(LogbookEntry, on_delete=models.CASCADE, related_name="feedback")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="logbook_feedback")
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.author} on {self.entry}"
