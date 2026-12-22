"""
Shared models used across the whole project.

- TimeStampedModel: an abstract base that adds created/updated times.
- AuditLog: a permanent record of security-relevant actions
  (logins, failed logins, account changes, status changes, assessments).
"""

from django.conf import settings
from django.db import models


class TimeStampedModel(models.Model):
    """Abstract base class: every subclass gets created_at and updated_at."""

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AuditLog(models.Model):
    """
    One row per important action. Rows are only ever added, never edited,
    so the log can be trusted as a history of what happened.
    """

    # SET_NULL keeps the log entry even if the user account is later deleted.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=50, db_index=True)
    object_description = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-timestamp"]

    def __str__(self):
        who = self.user.username if self.user else "anonymous"
        return f"{self.timestamp:%Y-%m-%d %H:%M} {who}: {self.action}"


class SystemSettings(models.Model):
    """
    A single row of settings the administrator can change without editing code.
    Always read it with SystemSettings.load().
    """

    academic_year = models.CharField(max_length=20, default="2026/2027",
                                     help_text="Shown on dashboards and reports, e.g. 2026/2027.")
    logbook_grace_days = models.PositiveSmallIntegerField(
        default=3, help_text="Days after a week ends before its missing logbook entry counts as overdue.")
    submissions_open = models.BooleanField(
        "placement submissions open",
        default=True, help_text="When switched off, students cannot submit new placement acceptance letters.")

    # Printed on every introduction letter. Set them to the university's real details.
    university_name = models.CharField(max_length=150, default="DAMS Demo University")
    university_address = models.CharField(
        max_length=255, default="P.O. Box 0000-00000, Nairobi, Kenya",
        help_text="Postal address shown in the letter heading.")
    university_phone = models.CharField(max_length=60, blank=True, default="+254 700 000 000")
    university_email = models.EmailField(blank=True, default="attachment@demo-university.example.com")
    letter_office = models.CharField(
        max_length=150, default="Office of the Industrial Attachment Coordinator",
        help_text="The office the letter comes from.")
    letter_signatory_name = models.CharField(max_length=120, default="Attachment Coordinator",
                                             help_text="Name printed under the signature line.")
    letter_signatory_title = models.CharField(max_length=120, default="Industrial Attachment Coordinator")
    letter_reference_prefix = models.CharField(
        max_length=20, default="DAMS",
        help_text="Start of every letter reference number, e.g. DAMS gives DAMS/IL/2026/00001.")
    letter_valid_days = models.PositiveSmallIntegerField(
        default=180, help_text="How many days an introduction letter stays valid after it is issued.")

    class Meta:
        verbose_name = verbose_name_plural = "system settings"

    def __str__(self):
        return "System settings"

    def save(self, *args, **kwargs):
        self.pk = 1  # there is only ever one row
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
