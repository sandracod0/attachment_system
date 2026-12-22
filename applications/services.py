"""
Placement submission rules. Every status change goes through this file.

The allowed moves are written down once, in ALLOWED_TRANSITIONS. Any other
move (for example approving a rejected submission, or editing an approved
one) raises WorkflowError, whether it comes from a web page, a test or a script.
"""

import os

from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from django.utils.text import get_valid_filename

from accounts.models import Role, User
from core.audit import log_action
from core.models import SystemSettings
from documents.models import Document, DocumentStatus, DocumentType, IntroductionLetter
from notifications.services import notify, notify_many
from organisations.models import Organisation
from placements.models import Placement

from .models import OPEN_STATUSES, PlacementSubmission, SubmissionStatus as S


class WorkflowError(Exception):
    """Raised when an action is not allowed in the submission's current state."""


ALLOWED_TRANSITIONS = {
    S.SUBMITTED: {S.UNDER_VERIFICATION, S.APPROVED, S.REJECTED, S.RESUBMISSION_REQUIRED},
    S.UNDER_VERIFICATION: {S.APPROVED, S.REJECTED, S.RESUBMISSION_REQUIRED},
    S.RESUBMISSION_REQUIRED: {S.SUBMITTED},
    S.APPROVED: set(),  # final: the attachment continues on the Placement
    S.REJECTED: set(),  # final: the student may make a new submission
}
DECISIONS = (S.APPROVED, S.REJECTED, S.RESUBMISSION_REQUIRED)


def check_transition(submission, new_status):
    if new_status not in ALLOWED_TRANSITIONS[submission.status]:
        raise WorkflowError(
            f"A submission that is '{submission.get_status_display()}' cannot become "
            f"'{S(new_status).label}'."
        )


def _lock(submission):
    """Re-read the row with a lock so two people cannot change it at the same
    moment (e.g. two coordinators clicking Approve together)."""
    return PlacementSubmission.objects.select_for_update().get(pk=submission.pk)


def _student_link(sub):
    return reverse("submissions:detail", args=[sub.pk])


def latest_letter(student):
    """The student's most recent introduction letter that was not revoked."""
    return IntroductionLetter.objects.filter(student=student, is_revoked=False).order_by("-issued_at").first()


def open_submission(student):
    """The student's submission that is still in progress or approved, if any."""
    return PlacementSubmission.objects.filter(student=student, status__in=OPEN_STATUSES).first()


def _attach_letter(submission, uploaded_file, student, request):
    doc = Document.objects.create(
        owner=student, submission=submission, document_type=DocumentType.ACCEPTANCE_LETTER,
        file=uploaded_file, original_name=_clean_name(uploaded_file.name),
    )
    log_action(student, "DOCUMENT_UPLOADED", f"Acceptance letter '{doc.original_name}' (#{doc.pk})", request)
    return doc


def _clean_name(name):
    return get_valid_filename(os.path.basename(name))[:255] or "acceptance_letter"


def _tell_coordinators(sub, verb):
    notify_many(
        User.objects.filter(role=Role.COORDINATOR, is_active=True),
        f"{sub.student} {verb} a placement at {sub.organisation_name} for verification.",
        reverse("submissions:review", args=[sub.pk]),
    )


@transaction.atomic
def create_submission(form, *, student, request=None):
    """
    The student submits the placement they secured: the organisation's
    details and the acceptance letter, in one step.
    """
    User.objects.select_for_update().get(pk=student.pk)  # one submission at a time per student
    if not SystemSettings.load().submissions_open:
        raise WorkflowError("Placement submissions are currently closed. Please check with the attachment office.")
    letter = latest_letter(student)
    if letter is None:
        raise WorkflowError("Generate your introduction letter first. You need it to approach organisations.")
    existing = open_submission(student)
    if existing:
        raise WorkflowError(
            f"You already have a placement submission that is '{existing.get_status_display()}'. "
            "You can submit a new one only if it is rejected.")

    sub = form.save(commit=False)
    sub.student = student
    sub.introduction_letter = letter
    sub.status = S.SUBMITTED
    sub.submitted_at = timezone.now()
    sub.save()
    _attach_letter(sub, form.cleaned_data["acceptance_letter"], student, request)

    log_action(student, "SUBMISSION_CREATED", f"Placement submission #{sub.pk} ({sub.organisation_name})", request)
    _tell_coordinators(sub, "submitted")
    notify(student, f"Your placement at {sub.organisation_name} was submitted for verification.", _student_link(sub))
    return sub


@transaction.atomic
def resubmit(form, *, student, request=None):
    """After 'Resubmission required': the student corrects the details and/or
    uploads a corrected letter, and sends it back for verification."""
    sub = _lock(form.instance)
    if sub.student_id != student.pk:
        raise WorkflowError("You can only change your own submissions.")
    check_transition(sub, S.SUBMITTED)
    sub = form.save(commit=False)
    sub.status = S.SUBMITTED
    sub.submitted_at = timezone.now()
    sub.verification_started_at = None
    sub.save()
    if form.cleaned_data.get("acceptance_letter"):
        _attach_letter(sub, form.cleaned_data["acceptance_letter"], student, request)
    log_action(student, "SUBMISSION_RESUBMITTED", f"Placement submission #{sub.pk}", request)
    _tell_coordinators(sub, "resubmitted")
    notify(student, f"Your corrected placement at {sub.organisation_name} was sent for verification.", _student_link(sub))
    return sub


@transaction.atomic
def start_verification(submission, *, coordinator, request=None):
    sub = _lock(submission)
    check_transition(sub, S.UNDER_VERIFICATION)
    sub.status = S.UNDER_VERIFICATION
    sub.verification_started_at = timezone.now()
    sub.save(update_fields=["status", "verification_started_at", "updated_at"])
    log_action(coordinator, "SUBMISSION_UNDER_VERIFICATION", f"Placement submission #{sub.pk} of {sub.student}", request)
    notify(sub.student, f"The attachment office is verifying your placement at {sub.organisation_name}.",
           _student_link(sub))
    return sub


def _organisation_record(sub):
    """Find the internal organisation record with the same name (ignoring
    capital letters), or create one from the submission's details."""
    org = Organisation.objects.filter(name__iexact=sub.organisation_name.strip()).first()
    if org is None:
        org = Organisation.objects.create(
            name=sub.organisation_name.strip(), address=sub.organisation_address,
            email=sub.organisation_email, phone=sub.organisation_phone,
        )
    return org


@transaction.atomic
def decide_submission(submission, *, coordinator, decision, comment="", request=None):
    """
    The coordinator approves, rejects or asks for a resubmission.

    Approving also creates the Placement and marks the acceptance letter as
    verified. All of it happens inside ONE database transaction: if any part
    fails, nothing is saved, so there is never an approved submission
    without a placement.
    """
    if decision not in DECISIONS:
        raise WorkflowError("Unknown decision.")
    if decision in (S.REJECTED, S.RESUBMISSION_REQUIRED) and not comment.strip():
        raise WorkflowError("Please give a reason so the student knows what to do.")
    sub = _lock(submission)
    check_transition(sub, decision)
    letter = sub.acceptance_letter
    if decision == S.APPROVED and letter is None:
        raise WorkflowError("This submission has no acceptance letter, so it cannot be approved.")
    if decision == S.APPROVED and Placement.objects.filter(submission__student=sub.student).exists():
        raise WorkflowError("This student already has a confirmed placement.")

    now = timezone.now()
    old = sub.get_status_display()
    sub.status = decision
    sub.coordinator_comment = comment.strip()
    sub.decided_at = now
    sub.decided_by = coordinator

    placement = None
    if decision == S.APPROVED:
        sub.organisation = _organisation_record(sub)
        sub.save()
        placement = Placement.objects.create(
            submission=sub, start_date=sub.start_date, end_date=sub.end_date,
            confirmed_by=coordinator, confirmed_at=now,
        )
    else:
        sub.save()

    # The latest acceptance letter takes the same verdict as the submission.
    if letter and letter.status == DocumentStatus.PENDING:
        letter.status = DocumentStatus.VERIFIED if decision == S.APPROVED else DocumentStatus.REJECTED
        letter.reviewer_comment = comment.strip()[:255]
        letter.verified_by = coordinator
        letter.verified_at = now
        letter.save()

    log_action(coordinator, "SUBMISSION_" + decision.upper(),
               f"Placement submission #{sub.pk} by {sub.student}: {old} → {sub.get_status_display()}", request)
    messages_for = {
        S.APPROVED: f"Your placement at {sub.organisation_name} was approved. You can now start your attachment records.",
        S.RESUBMISSION_REQUIRED: f"Your placement submission for {sub.organisation_name} needs corrections: {comment.strip()}",
        S.REJECTED: f"Your placement submission for {sub.organisation_name} was rejected: {comment.strip()}",
    }
    notify(sub.student, messages_for[decision][:250], _student_link(sub))
    return placement


# ---------------------------------------------------------------------------
# The student's attachment status (shown on dashboards and in reports)
# ---------------------------------------------------------------------------
NOT_YET_APPLIED = "Not yet applied for placement"
AWAITING_PLACEMENT = "Awaiting placement"


def attachment_status(student, *, latest_submission=None, has_letter=None):
    """
    One of the seven placement statuses, worked out from the student's records:

    1. Not yet applied for placement - no introduction letter and no submission
    2. Awaiting placement            - has a letter, has not submitted a placement yet
    3-7. the status of the latest placement submission (submitted, under
         verification, approved, rejected, resubmission required)

    The first two are not stored anywhere: they follow from what exists, so
    they can never disagree with the records.
    """
    sub = latest_submission if latest_submission is not None else (
        PlacementSubmission.objects.filter(student=student).order_by("-created_at").first())
    if sub is not None:
        return sub.get_status_display()
    if has_letter is None:
        has_letter = IntroductionLetter.objects.filter(student=student, is_revoked=False).exists()
    return AWAITING_PLACEMENT if has_letter else NOT_YET_APPLIED
