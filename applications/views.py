"""
Placement submission views.

Object-level security: student views always look the submission up with
`student=request.user`. If a student types another student's submission
number into the address bar, the lookup finds nothing and returns 404.
"""

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role
from core.permissions import RoleRequiredMixin, role_required

from . import services
from .forms import DecisionForm, SubmissionForm
from .models import PlacementSubmission, SubmissionStatus


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------
class MySubmissionListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.STUDENT,)
    template_name = "submissions/my_list.html"
    paginate_by = 10

    def get_queryset(self):
        return PlacementSubmission.objects.filter(student=self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["open_submission"] = services.open_submission(self.request.user)
        ctx["letter"] = services.latest_letter(self.request.user)
        return ctx


@role_required(Role.STUDENT)
def submission_create(request):
    """Upload the acceptance letter and the organisation's details."""
    existing = services.open_submission(request.user)
    if existing:
        messages.info(request, f"You already have a placement submission that is '{existing.get_status_display()}'.")
        return redirect("submissions:detail", pk=existing.pk)
    if services.latest_letter(request.user) is None:
        messages.info(request, "Generate your introduction letter first. You need it to approach organisations.")
        return redirect("documents:my_letter")
    form = SubmissionForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            sub = services.create_submission(form, student=request.user, request=request)
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Your placement was submitted. The attachment office will verify it.")
            return redirect("submissions:detail", pk=sub.pk)
    return render(request, "submissions/submission_form.html", {"form": form, "sub": None})


@role_required(Role.STUDENT)
def submission_edit(request, pk):
    """Correct a submission after the coordinator asked for a resubmission."""
    sub = get_object_or_404(PlacementSubmission, pk=pk, student=request.user)
    if not sub.is_editable:
        messages.error(request, "This submission can only be changed when the attachment office asks for corrections.")
        return redirect("submissions:detail", pk=sub.pk)
    form = SubmissionForm(request.POST or None, request.FILES or None, instance=sub)
    if request.method == "POST" and form.is_valid():
        try:
            services.resubmit(form, student=request.user, request=request)
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Your corrected submission was sent for verification.")
            return redirect("submissions:detail", pk=sub.pk)
    return render(request, "submissions/submission_form.html", {"form": form, "sub": sub})


@role_required(Role.STUDENT)
def submission_detail(request, pk):
    sub = get_object_or_404(PlacementSubmission.objects.select_related("introduction_letter"),
                            pk=pk, student=request.user)
    return render(request, "submissions/submission_detail.html", {
        "sub": sub,
        "documents": sub.documents.all(),
        "placement": getattr(sub, "placement", None),
    })


# ---------------------------------------------------------------------------
# Attachment coordinator: the placement verification dashboard
# ---------------------------------------------------------------------------
class VerificationListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "submissions/review_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = PlacementSubmission.objects.select_related("student__student_profile__programme")
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "waiting")
        if q:
            qs = qs.filter(
                Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
                | Q(student__student_profile__registration_number__icontains=q)
                | Q(organisation_name__icontains=q)
            )
        if status == "waiting":
            qs = qs.filter(status__in=[SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION])
        elif status in SubmissionStatus.values:
            qs = qs.filter(status=status)
        # Oldest first, so nobody waits too long.
        return qs.order_by("submitted_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = SubmissionStatus.choices
        ctx["current_status"] = self.request.GET.get("status", "waiting")
        counts = {}
        for value in PlacementSubmission.objects.values_list("status", flat=True):
            counts[value] = counts.get(value, 0) + 1
        ctx["counts"] = counts
        ctx["waiting_count"] = counts.get(SubmissionStatus.SUBMITTED, 0) + counts.get(SubmissionStatus.UNDER_VERIFICATION, 0)
        return ctx


@role_required(Role.COORDINATOR)
def submission_review(request, pk):
    sub = get_object_or_404(
        PlacementSubmission.objects.select_related("student__student_profile__programme__department",
                                                   "introduction_letter", "decided_by"), pk=pk,
    )
    form = DecisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            placement = services.decide_submission(
                sub, coordinator=request.user, decision=form.cleaned_data["decision"],
                comment=form.cleaned_data["comment"], request=request,
            )
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            if placement:
                messages.success(request, "Placement approved. Now assign the student's supervisors.")
                return redirect("placements:detail", pk=placement.pk)
            messages.success(request, "Your decision was saved and the student was notified.")
            return redirect("submissions:review_list")
    return render(request, "submissions/review_detail.html", {
        "sub": sub, "form": form, "documents": sub.documents.all(),
        "history": PlacementSubmission.objects.filter(student=sub.student).exclude(pk=sub.pk),
        "can_decide": sub.awaiting_decision,
    })


@require_POST
@role_required(Role.COORDINATOR)
def submission_start(request, pk):
    sub = get_object_or_404(PlacementSubmission, pk=pk)
    try:
        services.start_verification(sub, coordinator=request.user, request=request)
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Marked as under verification. The student can see this.")
    return redirect("submissions:review", pk=pk)
