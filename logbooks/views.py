"""
Logbook views.

All look-ups go through placements_visible_to() / entries_visible_to(), so
a student sees only their own logbook and a supervisor only the logbooks
of students they currently supervise. Anything else returns 404.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.models import Role
from core.permissions import role_required
from placements.models import PlacementStatus
from placements.services import placements_visible_to

from . import services
from .forms import CommentForm, LogbookEntryForm, ReviewForm
from .models import EntryStatus, LogbookEntry


@login_required
def placement_logbook(request, placement_pk):
    placement = get_object_or_404(placements_visible_to(request.user), pk=placement_pk)
    entries = {e.week_number: e for e in placement.logbook_entries.all()}
    progress = services.progress(placement)
    started = set(services.started_weeks(placement))
    weeks = [{
        "number": n,
        "entry": entries.get(n),
        "missing": n in progress["missing"],
        "started": n in started,
    } for n in range(1, progress["total_weeks"] + 1)]
    can_write = (request.user == placement.student and placement.status == PlacementStatus.ACTIVE
                 and any(w["started"] and not w["entry"] for w in weeks))
    return render(request, "logbooks/placement_logbook.html", {
        "placement": placement, "weeks": weeks, "progress": progress, "can_write": can_write,
    })


@role_required(Role.STUDENT)
def my_logbook(request):
    """Shortcut from the navbar: the logbook of the student's latest active placement."""
    placement = (placements_visible_to(request.user).filter(status=PlacementStatus.ACTIVE)
                 .order_by("-start_date").first()
                 or placements_visible_to(request.user).order_by("-start_date").first())
    if placement is None:
        messages.info(request, "Your logbook opens once you have an approved placement.")
        return redirect("applications:mine")
    return redirect("logbooks:placement", placement_pk=placement.pk)


@role_required(Role.STUDENT)
def entry_form(request, placement_pk=None, pk=None):
    """New entry (placement_pk) or edit an existing draft/returned entry (pk)."""
    if pk:
        entry = get_object_or_404(LogbookEntry, pk=pk, placement__application__student=request.user)
        placement = entry.placement
        if not entry.is_editable:
            messages.error(request, "This entry can no longer be edited.")
            return redirect("logbooks:detail", pk=entry.pk)
    else:
        entry = None
        placement = get_object_or_404(placements_visible_to(request.user), pk=placement_pk)
    used = set(placement.logbook_entries.values_list("week_number", flat=True))
    available = [w for w in services.started_weeks(placement) if w not in used]
    if entry is None and not available:
        messages.info(request, "There is no week left to write an entry for yet.")
        return redirect("logbooks:placement", placement_pk=placement.pk)

    initial = {}
    missing = services.missing_weeks(placement)
    if entry is None:
        # Suggest the earliest overdue week, otherwise the most recent week.
        initial["week_number"] = next((w for w in missing if w in available), available[-1])
    form = LogbookEntryForm(request.POST or None, instance=entry, placement=placement,
                            available_weeks=available, initial=initial)
    if request.method == "POST" and form.is_valid():
        try:
            entry = services.save_entry(form, placement=placement, student=request.user, request=request)
            if "submit" in request.POST:
                services.submit_entry(entry, student=request.user, request=request)
                messages.success(request, f"Week {entry.week_number} was submitted to your supervisors.")
            else:
                messages.success(request, f"Week {entry.week_number} was saved as a draft.")
        except services.LogbookError as exc:
            messages.error(request, str(exc))
        else:
            return redirect("logbooks:detail", pk=entry.pk)
    return render(request, "logbooks/entry_form.html", {"form": form, "entry": entry, "placement": placement})


@login_required
def entry_detail(request, pk):
    entry = get_object_or_404(services.entries_visible_to(request.user), pk=pk)
    is_reviewer = services.can_review(request.user, entry.placement)
    return render(request, "logbooks/entry_detail.html", {
        "entry": entry,
        "title": f"Week {entry.week_number}",
        "subtitle": f"{entry.placement.student.get_full_name()} · {entry.placement.organisation.name}",
        "feedback": entry.feedback.select_related("author"),
        "is_owner": request.user == entry.placement.student,
        "review_form": ReviewForm() if is_reviewer and entry.status == EntryStatus.SUBMITTED else None,
        "comment_form": CommentForm() if is_reviewer else None,
    })


@require_POST
@role_required(Role.STUDENT)
def entry_submit(request, pk):
    entry = get_object_or_404(LogbookEntry, pk=pk, placement__application__student=request.user)
    try:
        services.submit_entry(entry, student=request.user, request=request)
    except services.LogbookError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"Week {entry.week_number} was submitted.")
    return redirect("logbooks:detail", pk=pk)


@require_POST
@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def entry_review(request, pk):
    entry = get_object_or_404(services.entries_visible_to(request.user), pk=pk)
    form = ReviewForm(request.POST)
    if form.is_valid():
        try:
            services.review_entry(entry, reviewer=request.user, decision=form.cleaned_data["decision"],
                                  comment=form.cleaned_data["comment"], request=request)
        except services.LogbookError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Your review was saved and the student was notified.")
            return redirect("logbooks:review_queue")
    else:
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
    return redirect("logbooks:detail", pk=pk)


@require_POST
@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def entry_comment(request, pk):
    entry = get_object_or_404(services.entries_visible_to(request.user), pk=pk)
    form = CommentForm(request.POST)
    if form.is_valid():
        try:
            services.add_feedback(entry, author=request.user, comment=form.cleaned_data["comment"], request=request)
        except services.LogbookError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Comment added.")
    return redirect("logbooks:detail", pk=pk)


@role_required(Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR)
def review_queue(request):
    """Submitted entries waiting for this supervisor's review, oldest first."""
    entries = (services.entries_visible_to(request.user).filter(status=EntryStatus.SUBMITTED)
               .select_related("placement__application__student__student_profile").order_by("submitted_at"))
    return render(request, "logbooks/review_queue.html", {"entries": entries})
