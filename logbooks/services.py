"""
Logbook rules: who can see and review entries, which weeks are due or
overdue, and the draft -> submitted -> approved/returned workflow.
"""

import math
from datetime import timedelta

from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from core.audit import log_action
from core.models import SystemSettings
from notifications.services import notify, notify_many
from placements.models import PlacementStatus
from placements.services import placements_visible_to

from .models import EntryStatus as E, Feedback, LogbookEntry


class LogbookError(Exception):
    pass


ALLOWED_TRANSITIONS = {
    E.DRAFT: {E.SUBMITTED},
    E.RETURNED: {E.SUBMITTED},
    E.SUBMITTED: {E.APPROVED, E.RETURNED},
    E.APPROVED: set(),  # locked
}

# Entries that count as "handed in" for a week.
DONE_STATES = (E.SUBMITTED, E.APPROVED)


def check_transition(entry, new_status):
    if new_status not in ALLOWED_TRANSITIONS[entry.status]:
        raise LogbookError(f"A '{entry.get_status_display()}' entry cannot become '{E(new_status).label}'.")


# ---------------------------------------------------------------------------
# Access
# ---------------------------------------------------------------------------
def entries_visible_to(user):
    """Entries of the placements the user may see (same rules as placements)."""
    return LogbookEntry.objects.filter(placement__in=placements_visible_to(user)).select_related(
        "placement__application__student", "placement__application__organisation")


def active_supervisors(placement):
    allocation = placement.active_allocation
    if allocation is None:
        return []
    return [u for u in (allocation.academic_supervisor, allocation.industry_supervisor) if u is not None]


def can_review(user, placement):
    """Only the CURRENTLY allocated academic or industry supervisor may review."""
    return user in active_supervisors(placement)


# ---------------------------------------------------------------------------
# Weeks
# ---------------------------------------------------------------------------
def total_weeks(placement):
    """Number of logbook weeks. A placement from Monday 1st to Monday 85th
    (exactly 12 weeks later) has 12 weeks; any part-week at the end counts
    as one more week."""
    days = (placement.end_date - placement.start_date).days
    return max(1, math.ceil(days / 7))


def started_weeks(placement, today=None):
    """Weeks that have begun (a student may write an entry for these)."""
    today = today or timezone.localdate()
    if today < placement.start_date:
        return []
    elapsed = (today - placement.start_date).days // 7 + 1
    return list(range(1, min(elapsed, total_weeks(placement)) + 1))


def due_weeks(placement, today=None, grace_days=None):
    """Weeks whose last day plus the grace period has passed."""
    today = today or timezone.localdate()
    if grace_days is None:
        grace_days = SystemSettings.load().logbook_grace_days
    due = []
    for week in range(1, total_weeks(placement) + 1):
        week_end = placement.start_date + timedelta(weeks=week - 1, days=6)
        if week_end + timedelta(days=grace_days) < today:
            due.append(week)
    return due


def missing_weeks(placement, today=None, grace_days=None):
    """Due weeks with no submitted or approved entry - i.e. overdue weeks.
    Drafts and returned entries still count as missing, because the
    supervisor has nothing acceptable for that week yet."""
    done = set(placement.logbook_entries.filter(status__in=DONE_STATES).values_list("week_number", flat=True))
    return [w for w in due_weeks(placement, today, grace_days) if w not in done]


def progress(placement, today=None, grace_days=None):
    """Summary numbers used by dashboards, the placement page and reports."""
    counts = {s: 0 for s in E.values}
    for status in placement.logbook_entries.values_list("status", flat=True):
        counts[status] += 1
    total = total_weeks(placement)
    missing = missing_weeks(placement, today, grace_days)
    return {
        "total_weeks": total, "due": len(due_weeks(placement, today, grace_days)),
        "approved": counts[E.APPROVED], "submitted": counts[E.SUBMITTED],
        "returned": counts[E.RETURNED], "draft": counts[E.DRAFT],
        "missing": missing, "percent": round(100 * counts[E.APPROVED] / total),
    }


# ---------------------------------------------------------------------------
# Workflow
# ---------------------------------------------------------------------------
def _entry_link(entry):
    return reverse("logbooks:detail", args=[entry.pk])


def save_entry(form, *, placement, student, request=None):
    """Create or update a draft/returned entry for the student's own active placement."""
    if placement.student != student:
        raise LogbookError("You can only write logbook entries for your own placement.")
    if placement.status != PlacementStatus.ACTIVE:
        raise LogbookError("This placement is completed; its logbook can no longer change.")
    entry = form.instance
    if entry.pk and not LogbookEntry.objects.get(pk=entry.pk).is_editable:
        raise LogbookError("Only draft or returned entries can be edited.")
    if entry.week_number not in started_weeks(placement):
        raise LogbookError("You can only write entries for weeks that have started.")
    entry.placement = placement
    entry = form.save()
    log_action(student, "LOGBOOK_SAVED", f"Week {entry.week_number} (entry #{entry.pk})", request)
    return entry


@transaction.atomic
def submit_entry(entry, *, student, request=None):
    entry = LogbookEntry.objects.select_for_update().select_related("placement__application").get(pk=entry.pk)
    if entry.placement.student != student:
        raise LogbookError("You can only submit your own entries.")
    check_transition(entry, E.SUBMITTED)
    entry.status = E.SUBMITTED
    entry.submitted_at = timezone.now()
    entry.save(update_fields=["status", "submitted_at", "updated_at"])
    log_action(student, "LOGBOOK_SUBMITTED", f"Week {entry.week_number} (entry #{entry.pk})", request)
    notify_many(active_supervisors(entry.placement),
                f"{student} submitted logbook week {entry.week_number} for review.", _entry_link(entry))
    return entry


@transaction.atomic
def review_entry(entry, *, reviewer, decision, comment="", request=None):
    """A current supervisor approves (locks) or returns a submitted entry."""
    entry = LogbookEntry.objects.select_for_update().select_related("placement__application").get(pk=entry.pk)
    if not can_review(reviewer, entry.placement):
        raise LogbookError("Only the student's current supervisors can review this entry.")
    if decision not in (E.APPROVED, E.RETURNED):
        raise LogbookError("Unknown decision.")
    if decision == E.RETURNED and not comment.strip():
        raise LogbookError("Please tell the student what to change.")
    check_transition(entry, decision)
    entry.status = decision
    entry.reviewed_by = reviewer
    entry.reviewed_at = timezone.now()
    entry.save(update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"])
    if comment.strip():
        Feedback.objects.create(entry=entry, author=reviewer, comment=comment.strip())
    log_action(reviewer, "LOGBOOK_" + decision.upper(),
               f"Week {entry.week_number} of {entry.placement.student} (entry #{entry.pk})", request)
    verb = "approved" if decision == E.APPROVED else "returned for changes"
    notify(entry.placement.student, f"Your logbook week {entry.week_number} was {verb} by {reviewer}.",
           _entry_link(entry))
    return entry


@transaction.atomic
def add_feedback(entry, *, author, comment, request=None):
    """A current supervisor adds a comment without changing the status."""
    if not can_review(author, entry.placement):
        raise LogbookError("Only the student's current supervisors can comment.")
    if not comment.strip():
        raise LogbookError("The comment is empty.")
    fb = Feedback.objects.create(entry=entry, author=author, comment=comment.strip())
    notify(entry.placement.student, f"{author} commented on your logbook week {entry.week_number}.",
           _entry_link(entry))
    return fb
