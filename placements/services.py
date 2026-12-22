"""Placement access rules, supervisor allocation and placement updates."""

from django.db import transaction
from django.urls import reverse

from accounts.models import Role
from core.audit import log_action
from notifications.services import notify

from .models import Placement, PlacementStatus, SupervisorAllocation


class PlacementError(Exception):
    pass


def placements_visible_to(user):
    """
    The single place that decides who may see which placements:
    - student: their own placement(s)
    - academic / industry supervisor: placements where they are in the
      ACTIVE allocation (after re-allocation, the old supervisor loses access)
    - coordinator: all
    - administrator: none
    """
    qs = Placement.objects.select_related("submission__student__student_profile", "submission__organisation")
    if user.role == Role.STUDENT:
        return qs.filter(submission__student=user)
    if user.role == Role.ACADEMIC_SUPERVISOR:
        return qs.filter(allocations__academic_supervisor=user, allocations__is_active=True).distinct()
    if user.role == Role.INDUSTRY_SUPERVISOR:
        return qs.filter(allocations__industry_supervisor=user, allocations__is_active=True).distinct()
    if user.role == Role.COORDINATOR:
        return qs
    return qs.none()


@transaction.atomic
def allocate_supervisors(placement, *, academic_supervisor, industry_supervisor=None, by, request=None):
    """
    Give a placement its supervisors. Any previous allocation is kept as
    history (is_active=False) and a new active row is added. The placement
    row is locked first so two coordinators cannot allocate at the same time
    and end up with two "active" rows.
    """
    placement = Placement.objects.select_for_update().get(pk=placement.pk)
    if academic_supervisor.role != Role.ACADEMIC_SUPERVISOR or not academic_supervisor.is_active:
        raise PlacementError("Choose an active academic supervisor.")
    if industry_supervisor is not None:
        if industry_supervisor.role != Role.INDUSTRY_SUPERVISOR or not industry_supervisor.is_active:
            raise PlacementError("Choose an active industry supervisor.")
        profile = getattr(industry_supervisor, "industry_profile", None)
        if profile is None or profile.organisation_id != placement.submission.organisation_id:
            raise PlacementError("The industry supervisor must work at the placement's organisation.")

    current = placement.allocations.filter(is_active=True).first()
    if (current and current.academic_supervisor_id == academic_supervisor.pk
            and current.industry_supervisor_id == getattr(industry_supervisor, "pk", None)):
        raise PlacementError("These supervisors are already allocated.")
    placement.allocations.filter(is_active=True).update(is_active=False)
    allocation = SupervisorAllocation.objects.create(
        placement=placement, academic_supervisor=academic_supervisor,
        industry_supervisor=industry_supervisor, allocated_by=by,
    )

    log_action(by, "SUPERVISOR_ALLOCATED",
               f"Placement #{placement.pk}: academic {academic_supervisor}, industry {industry_supervisor or '—'}",
               request)
    link = reverse("placements:detail", args=[placement.pk])
    student = placement.student
    notify(student, f"Supervisors allocated: {academic_supervisor} (academic)"
                    f"{f' and {industry_supervisor} (industry)' if industry_supervisor else ''}.", link)
    notify(academic_supervisor, f"You have been allocated {student} ({placement.organisation}) to supervise.", link)
    if industry_supervisor:
        notify(industry_supervisor, f"You are the workplace supervisor for {student}.", link)
    # Tell supervisors who were replaced, so they know why the student disappeared.
    if current:
        for old in {current.academic_supervisor, current.industry_supervisor} - {academic_supervisor, industry_supervisor, None}:
            notify(old, f"You are no longer supervising {student}.")
    return allocation


def update_placement(form, *, by, request=None):
    """Save confirmed dates or mark the placement completed."""
    placement = form.save()
    log_action(by, "PLACEMENT_UPDATED",
               f"Placement #{placement.pk}: {placement.start_date} to {placement.end_date}, {placement.get_status_display()}",
               request)
    if "status" in form.changed_data and placement.status == PlacementStatus.COMPLETED:
        notify(placement.student, "Your attachment placement has been marked as completed.",
               reverse("placements:detail", args=[placement.pk]))
    return placement


@transaction.atomic
def record_supervision(placement, *, supervisor, form, request=None):
    """Save a supervision activity. Only the placement's CURRENT supervisors may record one."""
    if not is_active_supervisor(supervisor, placement):
        raise PlacementError("Only this placement's current supervisors can record supervision activities.")
    activity = form.save(commit=False)
    activity.placement = placement
    activity.supervisor = supervisor
    activity.save()
    log_action(supervisor, "SUPERVISION_RECORDED",
               f"{activity.get_kind_display()} on {activity.activity_date} for placement #{placement.pk}", request)
    notify(placement.student, f"{supervisor} recorded a {activity.get_kind_display().lower()} on "
                              f"{activity.activity_date:%d %b %Y}.", reverse("placements:detail", args=[placement.pk]))
    return activity


def is_active_supervisor(user, placement):
    field = {Role.ACADEMIC_SUPERVISOR: "academic_supervisor", Role.INDUSTRY_SUPERVISOR: "industry_supervisor"}.get(user.role)
    return bool(field) and placement.allocations.filter(is_active=True, **{field: user}).exists()
