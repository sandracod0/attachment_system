"""In-app notifications. Created only through notifications.services.notify()."""

from django.conf import settings
from django.db import models


class Notification(models.Model):
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    message = models.CharField(max_length=255)
    # An internal path such as /applications/5/ (never an external URL).
    link = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"To {self.recipient}: {self.message[:40]}"


class Announcement(models.Model):
    """
    A notice from the coordinator or administrator to many people.

    The full text is kept here (it can be long). Each recipient also gets a
    short Notification with the title, which links to this announcement,
    because notification messages are limited to 255 characters.
    """

    AUDIENCES = [
        ("students", "All active students"),
        ("placed", "Students with a confirmed placement"),
        ("supervisors", "All academic and industry supervisors"),
        ("everyone", "All students and supervisors"),
    ]

    title = models.CharField(max_length=150)
    body = models.TextField("message")
    audience = models.CharField(max_length=20, choices=AUDIENCES)
    programme = models.ForeignKey("accounts.Programme", on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name="+", help_text="Set when a student audience was limited to one programme.")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    # Who received it: only they (and the attachment office) can open it.
    recipients = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="announcements_received", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title
