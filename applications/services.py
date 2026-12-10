"""
Application workflow rules. Every status change goes through this file.

The allowed moves are written down once, in ALLOWED_TRANSITIONS. Any other
move (for example approving a draft, or editing an approved application)
raises WorkflowError, whether it comes from a web page, a test or a script.
"""

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from core.audit import log_action
from core.models import SystemSettings
from notifications.services import notify, notify_many
from placements.models import Placement

from .models import Application, ApplicationStatus as S


class WorkflowError(Exception):
    """Raised when an action is not allowed in the application's current state."""


ALLOWED_TRANSITIONS = {
    S.DRAFT: {S.SUBMITTED},
    S.RETURNED: {S.SUBMITTED},
    S.SUBMITTED: {S.APPROVED, S.RETURNED, S.REJECTED},
    S.APPROVED: set(),  # final
    S.REJECTED: set(),  # final
}


def check_transition(application, new_status):
    if new_status not in ALLOWED_TRANSITIONS[application.status]:
        raise WorkflowError(
            f"An application that is '{application.get_status_display()}' cannot become "
            f"'{S(new_status).label}'."
        )


def _lock(application):
    """Re-read the row with a lock so two people cannot change it at the same
    moment (e.g. two coordinators clicking Approve together)."""
    return Application.objects.select_for_update().get(pk=application.pk)


def _student_link(app):
    return reverse("applications:detail", args=[app.pk])


def save_application(form, *, student, request=None):
    """Create a draft or save changes. Only drafts and returned applications can change."""
    app = form.instance
    if app.pk:
        if app.student_id != student.pk:
            raise WorkflowError("You can only edit your own applications.")
        if not Application.objects.get(pk=app.pk).is_editable:
            raise WorkflowError("This application can no longer be edited.")
    else:
        app.student = student
        app.status = S.DRAFT
    app = form.save()
    log_action(student, "APPLICATION_SAVED", f"Application #{app.pk} ({app.get_status_display()})", request)
    return app


@transaction.atomic
def submit_application(application, *, student, request=None):
    app = _lock(application)
    if app.student_id != student.pk:
        raise WorkflowError("You can only submit your own applications.")
    check_transition(app, S.SUBMITTED)
    if not SystemSettings.load().applications_open:
        raise WorkflowError("Applications are currently closed. Please check with the attachment office.")
    # A student may have several applications under review (or approved) at the
    # same time, e.g. while waiting to hear from different organisations.
    old = app.get_status_display()
    app.status = S.SUBMITTED
    app.submitted_at = timezone.now()
    app.save(update_fields=["status", "submitted_at", "updated_at"])
    log_action(student, "APPLICATION_SUBMITTED", f"Application #{app.pk}: {old} → Submitted", request)
    notify_many(
        User.objects.filter(role=Role.COORDINATOR, is_active=True),
        f"{student} submitted an application to {app.organisation}.",
        reverse("applications:review", args=[app.pk]),
    )
    notify(student, f"Your application to {app.organisation} was submitted for review.", _student_link(app))
    return app


@transaction.atomic
def delete_draft(application, *, student, request=None):
    app = _lock(application)
    if app.student_id != student.pk or app.status != S.DRAFT:
        raise WorkflowError("Only your own draft applications can be deleted.")
    pk = app.pk
    app.delete()
    log_action(student, "APPLICATION_DELETED", f"Draft application #{pk}", request)


@transaction.atomic
def decide_application(application, *, coordinator, decision, comment="", request=None):
    """
    Coordinator approves, returns or rejects a submitted application.

    Approving also creates the Placement. Both changes happen inside ONE
    database transaction: if creating the placement fails, the approval is
    rolled back too, so we never have an approved application without a placement.
    """
    if decision not in (S.APPROVED, S.RETURNED, S.REJECTED):
        raise WorkflowError("Unknown decision.")
    if decision in (S.RETURNED, S.REJECTED) and not comment.strip():
        raise WorkflowError("Please give a comment so the student knows why.")
    app = _lock(application)
    check_transition(app, decision)

    now = timezone.now()
    app.status = decision
    app.coordinator_comment = comment.strip()
    app.decided_at = now
    app.decided_by = coordinator
    app.save()

    placement = None
    if decision == S.APPROVED:
        placement = Placement.objects.create(
            application=app,
            start_date=app.proposed_start_date,
            end_date=app.proposed_end_date,
            confirmed_by=coordinator,
            confirmed_at=now,
        )

    log_action(coordinator, "APPLICATION_" + decision.upper(),
               f"Application #{app.pk} by {app.student}: Submitted → {app.get_status_display()}", request)
    messages_for = {
        S.APPROVED: f"Your application to {app.organisation} was approved. Your placement is confirmed.",
        S.RETURNED: f"Your application to {app.organisation} was returned for changes.",
        S.REJECTED: f"Your application to {app.organisation} was rejected.",
    }
    notify(app.student, messages_for[decision], _student_link(app))
    return placement
