"""
notify() - the one function every app calls to tell a user something.

It always stores an in-app Notification. It also sends an email through
Django's email backend (the console backend by default, which just prints
the email in the terminal). Email is sent only after the database
transaction commits, so nobody is emailed about a change that was rolled back,
and an email failure never breaks the action that triggered it.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import Notification

logger = logging.getLogger(__name__)


def _send_email(recipient, message, link):
    try:
        body = f"Hello {recipient.first_name or recipient.username},\n\n{message}\n"
        if link:
            # Emails need a full address; in-app links stay relative.
            body += f"\nOpen it here: {settings.SITE_URL}{link}\n"
        send_mail(f"[{settings.SITE_NAME}] {message[:70]}", body, None, [recipient.email])
    except Exception:  # noqa: BLE001 - email problems must not break the workflow
        logger.exception("Could not send notification email to user %s", recipient.pk)


def notify(recipient, message, link=""):
    """Create a notification for one user (and email them)."""
    if recipient is None or not recipient.is_active:
        return None
    notification = Notification.objects.create(recipient=recipient, message=message[:255], link=link)
    if recipient.email:
        transaction.on_commit(lambda: _send_email(recipient, message, link))
    return notification


def notify_many(recipients, message, link=""):
    for user in recipients:
        notify(user, message, link)


def mark_read(notification):
    if not notification.is_read:
        notification.is_read = True
        notification.save(update_fields=["is_read"])


def mark_all_read(user):
    return Notification.objects.filter(recipient=user, is_read=False).update(is_read=True)


def announcement_recipients(audience, programme=None):
    """The active users an announcement goes to."""
    from accounts.models import Role, User  # imported here: accounts imports this module
    students = User.objects.filter(role=Role.STUDENT, is_active=True)
    if programme is not None:
        students = students.filter(student_profile__programme=programme)
    supervisors = User.objects.filter(role__in=[Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR], is_active=True)
    if audience == "students":
        return students
    if audience == "placed":
        return students.filter(placement_submissions__placement__isnull=False).distinct()
    if audience == "supervisors":
        return supervisors
    return (students | supervisors).distinct()


def send_announcement(*, sender, audience, message, programme=None, request=None):
    from core.audit import log_action
    recipients = list(announcement_recipients(audience, programme))
    notify_many(recipients, f"Announcement: {message.strip()}", "")
    log_action(sender, "ANNOUNCEMENT_SENT", f"To {len(recipients)} users ({audience}"
               f"{', ' + programme.code if programme else ''}): {message.strip()[:120]}", request)
    return len(recipients)
