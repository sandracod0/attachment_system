"""
Assessment rules.

- Only the placement's CURRENT academic supervisor can give the academic
  assessment, and only its current industry supervisor the industry one.
- One assessment per assessor per placement (also a database constraint).
- Every score must be between 0 and the criterion's maximum.
- The total is calculated here from the scores, never typed in.
- Once submitted, an assessment is locked: no further changes.
"""

from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from accounts.models import Role, User
from core.audit import log_action
from notifications.services import notify, notify_many

from .models import Assessment, AssessmentCriterion, AssessmentScore, AssessorType


class AssessmentError(Exception):
    pass


ROLE_TO_TYPE = {
    Role.ACADEMIC_SUPERVISOR: AssessorType.ACADEMIC,
    Role.INDUSTRY_SUPERVISOR: AssessorType.INDUSTRY,
}


def assessor_type_for(user, placement):
    """Return 'academic'/'industry' if the user is the placement's current
    supervisor of that kind, otherwise None."""
    allocation = placement.active_allocation
    if allocation is None:
        return None
    if user.role == Role.ACADEMIC_SUPERVISOR and allocation.academic_supervisor_id == user.pk:
        return AssessorType.ACADEMIC
    if user.role == Role.INDUSTRY_SUPERVISOR and allocation.industry_supervisor_id == user.pk:
        return AssessorType.INDUSTRY
    return None


def active_criteria(assessor_type):
    return AssessmentCriterion.objects.filter(assessor_type=assessor_type, is_active=True)


def get_or_start(placement, assessor):
    kind = assessor_type_for(assessor, placement)
    if kind is None:
        raise AssessmentError("Only the student's current supervisor can assess this placement.")
    assessment, _ = Assessment.objects.get_or_create(
        placement=placement, assessor=assessor, defaults={"assessor_type": kind})
    return assessment


def calculate_total(scores):
    """Sum of the scores. Kept as a separate function so it is easy to test."""
    return sum((Decimal(s) for s in scores), Decimal("0"))


@transaction.atomic
def save_assessment(assessment, *, assessor, scores, comments="", submit=False, request=None):
    """
    Save marks. `scores` maps criterion id -> mark (may be empty while drafting).
    With submit=True every active criterion must have a mark, and the
    assessment is then locked.
    """
    assessment = Assessment.objects.select_for_update().select_related("placement").get(pk=assessment.pk)
    if assessment.assessor_id != assessor.pk:
        raise AssessmentError("You can only edit your own assessment.")
    if assessment.is_submitted:
        raise AssessmentError("This assessment has been submitted and is locked.")
    if assessor_type_for(assessor, assessment.placement) != assessment.assessor_type:
        raise AssessmentError("You are no longer this student's supervisor.")

    criteria = {c.pk: c for c in active_criteria(assessment.assessor_type)}
    clean = {}
    for criterion_id, raw in scores.items():
        criterion = criteria.get(int(criterion_id))
        if criterion is None:
            raise AssessmentError("Unknown or inactive criterion.")
        if raw in (None, ""):
            continue
        try:
            value = Decimal(str(raw))
        except InvalidOperation:
            raise AssessmentError(f"'{criterion.name}': enter a number.") from None
        if value < 0 or value > criterion.max_marks:
            raise AssessmentError(f"'{criterion.name}' must be between 0 and {criterion.max_marks}.")
        clean[criterion.pk] = value
    if submit:
        missing = [c.name for pk, c in criteria.items() if pk not in clean]
        if missing:
            raise AssessmentError("Give a mark for every criterion before submitting: " + ", ".join(missing))

    # Replace the stored scores with the new set (drops criteria since deactivated).
    assessment.scores.exclude(criterion_id__in=clean.keys()).delete()
    for criterion_id, value in clean.items():
        AssessmentScore.objects.update_or_create(
            assessment=assessment, criterion_id=criterion_id, defaults={"score": value})
    assessment.comments = comments.strip()
    assessment.total = calculate_total(clean.values())
    if submit:
        assessment.is_submitted = True
        assessment.submitted_at = timezone.now()
    assessment.save()

    if submit:
        placement = assessment.placement
        log_action(assessor, "ASSESSMENT_SUBMITTED",
                   f"{assessment.get_assessor_type_display()} assessment of {placement.student}: "
                   f"{assessment.total}/{sum(c.max_marks for c in criteria.values())}", request)
        link = reverse("placements:detail", args=[placement.pk])
        notify(placement.student, f"Your {assessment.get_assessor_type_display().lower()} assessment was submitted.", link)
        notify_many(User.objects.filter(role=Role.COORDINATOR, is_active=True),
                    f"{assessor} submitted the {assessment.get_assessor_type_display().lower()} assessment "
                    f"for {placement.student}.", link)
    return assessment


def status_for(placement):
    """{'academic': {...}, 'industry': {...}} with 'state' of submitted / in_progress / not_started."""
    result = {}
    by_type = {a.assessor_type: a for a in placement.assessments.all()}
    for kind, label in AssessorType.choices:
        a = by_type.get(kind)
        state = "not_started" if a is None else ("submitted" if a.is_submitted else "in_progress")
        result[kind] = {"label": label, "state": state, "assessment": a}
    return result


def criterion_in_use(criterion):
    return criterion.scores.exists()


def save_criterion(form, *, by, request=None):
    is_new = form.instance.pk is None
    criterion = form.save()
    log_action(by, "CRITERION_CREATED" if is_new else "CRITERION_UPDATED", str(criterion), request)
    return criterion


def toggle_criterion(criterion, *, by, request=None):
    criterion.is_active = not criterion.is_active
    criterion.save(update_fields=["is_active"])
    log_action(by, "CRITERION_" + ("ACTIVATED" if criterion.is_active else "DEACTIVATED"), str(criterion), request)
