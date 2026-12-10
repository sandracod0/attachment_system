"""Assessment views (supervisors) and criteria management (system administrator)."""

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Role
from core.permissions import role_required
from placements.services import placements_visible_to

from . import services
from .forms import AssessmentForm, CriterionForm
from .models import AssessmentCriterion


@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def assess(request, placement_pk):
    placement = get_object_or_404(placements_visible_to(request.user), pk=placement_pk)
    try:
        assessment = services.get_or_start(placement, request.user)
    except services.AssessmentError as exc:
        messages.error(request, str(exc))
        return redirect("placements:detail", pk=placement.pk)

    criteria = services.active_criteria(assessment.assessor_type)
    if assessment.is_submitted:
        return render(request, "assessments/assessment_view.html", {
            "assessment": assessment, "placement": placement,
            "scores": assessment.scores.select_related("criterion")})

    form = AssessmentForm(request.POST or None, criteria=criteria, assessment=assessment)
    if request.method == "POST" and form.is_valid():
        submit = "submit" in request.POST
        try:
            services.save_assessment(assessment, assessor=request.user, scores=form.scores(),
                                     comments=form.cleaned_data["comments"], submit=submit, request=request)
        except services.AssessmentError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Assessment submitted and locked." if submit else "Draft saved.")
            return redirect("assessments:assess", placement_pk=placement.pk)
    return render(request, "assessments/assessment_form.html", {
        "form": form, "assessment": assessment, "placement": placement,
        "max_total": sum(c.max_marks for c in criteria),
    })


# ---------------------------------------------------------------------------
# Criteria (system administrator)
# ---------------------------------------------------------------------------
@role_required(Role.ADMIN)
def criteria_list(request):
    criteria = AssessmentCriterion.objects.annotate(times_used=Count("scores"))
    totals = {}
    for c in criteria:
        if c.is_active:
            totals[c.get_assessor_type_display()] = totals.get(c.get_assessor_type_display(), 0) + c.max_marks
    return render(request, "assessments/criteria_list.html", {"criteria": criteria, "totals": totals})


@role_required(Role.ADMIN)
def criterion_form(request, pk=None):
    criterion = get_object_or_404(AssessmentCriterion, pk=pk) if pk else None
    in_use = bool(criterion and services.criterion_in_use(criterion))
    form = CriterionForm(request.POST or None, instance=criterion, in_use=in_use)
    if request.method == "POST" and form.is_valid():
        services.save_criterion(form, by=request.user, request=request)
        messages.success(request, "Criterion saved.")
        return redirect("assessments:criteria")
    return render(request, "assessments/criterion_form.html", {"form": form, "criterion": criterion})


@require_POST
@role_required(Role.ADMIN)
def criterion_toggle(request, pk):
    criterion = get_object_or_404(AssessmentCriterion, pk=pk)
    services.toggle_criterion(criterion, by=request.user, request=request)
    messages.success(request, f"'{criterion.name}' is now {'active' if criterion.is_active else 'inactive'}.")
    return redirect("assessments:criteria")
