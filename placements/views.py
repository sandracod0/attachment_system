"""
Placement views.

`placement_detail` is shared by students, supervisors and coordinators. It
looks the placement up through placements_visible_to(user), so each user
can only open the placements they are entitled to; any other id gives 404.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role, StudentProfile
from applications.models import PlacementSubmission, SubmissionStatus
from core.permissions import RoleRequiredMixin, role_required
from documents.forms import DocumentUploadForm
from documents.models import IntroductionLetter
from documents.services import documents_visible_to
from assessments.services import assessor_type_for, status_for as assessment_status_for
from logbooks.services import progress as logbook_progress

from . import services
from .forms import AllocationForm, PlacementUpdateForm, SupervisionActivityForm
from .models import Placement, PlacementStatus, SupervisionActivity, SupervisorAllocation


def _active_allocation_exists():
    return Exists(SupervisorAllocation.objects.filter(placement=OuterRef("pk"), is_active=True))


class PlacementListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "placements/placement_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = (Placement.objects.select_related("submission__student__student_profile", "submission__organisation")
              .annotate(is_allocated=_active_allocation_exists()))
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "")
        allocation = self.request.GET.get("allocation", "")
        if q:
            qs = qs.filter(Q(submission__student__first_name__icontains=q)
                           | Q(submission__student__last_name__icontains=q)
                           | Q(submission__student__student_profile__registration_number__icontains=q)
                           | Q(submission__organisation_name__icontains=q))
        if status in PlacementStatus.values:
            qs = qs.filter(status=status)
        if allocation == "yes":
            qs = qs.filter(is_allocated=True)
        elif allocation == "no":
            qs = qs.filter(is_allocated=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = PlacementStatus.choices
        return ctx


@login_required
def placement_detail(request, pk):
    placement = get_object_or_404(services.placements_visible_to(request.user), pk=pk)
    user = request.user
    ctx = {
        "placement": placement,
        "allocation": placement.active_allocation,
        "documents": documents_visible_to(user).filter(Q(placement=placement) | Q(submission=placement.submission)),
    }
    ctx["logbook"] = logbook_progress(placement)
    ctx["assessments"] = assessment_status_for(placement)
    ctx["my_assessor_type"] = assessor_type_for(user, placement)
    ctx["activities"] = placement.supervision_activities.select_related("supervisor")
    if user.role == Role.STUDENT:
        ctx["upload_form"] = DocumentUploadForm()
    if services.is_active_supervisor(user, placement):
        ctx["supervision_form"] = SupervisionActivityForm(fixed_placement=placement)
        ctx["can_review_documents"] = True
    if user.role == Role.COORDINATOR:
        ctx["can_review_documents"] = True
        ctx["allocation_form"] = AllocationForm(placement=placement)
        ctx["update_form"] = PlacementUpdateForm(instance=placement)
        ctx["history"] = placement.allocations.select_related("academic_supervisor", "industry_supervisor", "allocated_by")
    return render(request, "placements/placement_detail.html", ctx)


@require_POST
@role_required(Role.COORDINATOR)
def allocate(request, pk):
    placement = get_object_or_404(Placement, pk=pk)
    form = AllocationForm(request.POST, placement=placement)
    if form.is_valid():
        try:
            services.allocate_supervisors(
                placement, academic_supervisor=form.cleaned_data["academic_supervisor"],
                industry_supervisor=form.cleaned_data["industry_supervisor"], by=request.user, request=request,
            )
        except services.PlacementError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Supervisors allocated and notified.")
    else:
        messages.error(request, "Please choose a valid academic supervisor.")
    return redirect("placements:detail", pk=pk)


@require_POST
@role_required(Role.COORDINATOR)
def update(request, pk):
    placement = get_object_or_404(Placement, pk=pk)
    form = PlacementUpdateForm(request.POST, instance=placement)
    if form.is_valid():
        services.update_placement(form, by=request.user, request=request)
        messages.success(request, "Placement updated.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("placements:detail", pk=pk)


@role_required(Role.STUDENT)
def my_placement(request):
    """Open the student's placement. Without one, explain and go to their submissions."""
    placements = list(services.placements_visible_to(request.user).order_by("-start_date"))
    if not placements:
        messages.info(request, "You do not have a confirmed placement yet. It is created when the attachment "
                               "office approves your placement submission.")
        return redirect("submissions:mine")
    if len(placements) == 1:
        return redirect("placements:detail", pk=placements[0].pk)
    return render(request, "placements/my_placements.html", {"placements": placements})


class StudentListView(RoleRequiredMixin, ListView):
    """Coordinator's view of every student with their attachment progress."""

    allowed_roles = (Role.COORDINATOR,)
    template_name = "placements/student_list.html"
    paginate_by = 20

    def get_queryset(self):
        has_placement = Exists(Placement.objects.filter(submission__student=OuterRef("user")))
        pending = Exists(PlacementSubmission.objects.filter(
            student=OuterRef("user"),
            status__in=[SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION]))
        has_letter = Exists(IntroductionLetter.objects.filter(student=OuterRef("user"), is_revoked=False))
        qs = (StudentProfile.objects.select_related("user", "programme").filter(user__is_active=True)
              .annotate(has_placement=has_placement, has_pending=pending, has_letter=has_letter))
        q = self.request.GET.get("q", "").strip()
        state = self.request.GET.get("state", "")
        if q:
            qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
                           | Q(registration_number__icontains=q) | Q(programme__name__icontains=q) | Q(programme__code__icontains=q))
        if state == "placed":
            qs = qs.filter(has_placement=True)
        elif state == "unplaced":
            qs = qs.filter(has_placement=False)
        elif state == "pending":
            qs = qs.filter(has_pending=True)
        elif state == "no_letter":
            qs = qs.filter(has_letter=False, has_placement=False)
        return qs.order_by("registration_number")


# ---------------------------------------------------------------------------
# Supervision activities (academic and industry supervisors)
# ---------------------------------------------------------------------------
@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def supervision_log(request):
    """The supervisor's own record of visits, meetings and calls, with a form to add one."""
    mine = services.placements_visible_to(request.user)
    form = SupervisionActivityForm(request.POST or None, placements=mine)
    if request.method == "POST" and form.is_valid():
        try:
            services.record_supervision(form.cleaned_data["placement"], supervisor=request.user, form=form, request=request)
        except services.PlacementError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Supervision activity recorded. The student can see it on their placement page.")
            return redirect("placements:supervision_log")
    activities = (SupervisionActivity.objects.filter(supervisor=request.user)
                  .select_related("placement__submission__student__student_profile"))
    return render(request, "placements/supervision_log.html", {"form": form, "activities": activities[:50],
                                                               "has_students": mine.exists()})


@require_POST
@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def supervision_add(request, pk):
    """Quick add from a placement's page."""
    placement = get_object_or_404(services.placements_visible_to(request.user), pk=pk)
    form = SupervisionActivityForm(request.POST, fixed_placement=placement)
    if form.is_valid():
        try:
            services.record_supervision(placement, supervisor=request.user, form=form, request=request)
        except services.PlacementError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Supervision activity recorded.")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("placements:detail", pk=pk)
