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
