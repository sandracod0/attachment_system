"""
Core views: one dashboard per role, system settings and the audit log.
(The public home page at "/" lives in the landing app.)

`dashboard` looks at the user's role and redirects to the right page, so
every role has a single "Home" link in the navigation bar.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.generic import ListView

from accounts.models import Department, Programme, Role, StudentProfile, User
from applications.models import PlacementSubmission, SubmissionStatus
from applications.services import attachment_status
from documents.letters import current_letter
from documents.models import Document, DocumentStatus, IntroductionLetter
from placements.models import Placement, PlacementStatus
from assessments.models import AssessmentCriterion
from assessments.services import status_for as assessment_status_for
from logbooks import services as logbook_services
from logbooks.models import EntryStatus
from placements.services import placements_visible_to

from .audit import log_action
from .journey import student_journey
from .forms import SystemSettingsForm
from .models import AuditLog, SystemSettings
from .permissions import RoleRequiredMixin, role_required

DASHBOARD_FOR_ROLE = {
    Role.STUDENT: "core:dashboard_student",
    Role.ACADEMIC_SUPERVISOR: "core:dashboard_academic",
    Role.INDUSTRY_SUPERVISOR: "core:dashboard_industry",
    Role.COORDINATOR: "core:dashboard_coordinator",
    Role.ADMIN: "core:dashboard_admin",
}


@login_required
def dashboard(request):
    return redirect(DASHBOARD_FOR_ROLE[request.user.role])


@role_required(Role.STUDENT)
def dashboard_student(request):
    user = request.user
    profile = StudentProfile.objects.select_related("programme__department").filter(user=user).first()
    submission = PlacementSubmission.objects.filter(student=user).order_by("-created_at").first()
    placement = placements_visible_to(user).order_by("-start_date").first()
    return render(request, "core/dashboard_student.html", {
        "profile": profile,
        "journey": student_journey(user),
        "status_label": attachment_status(user, latest_submission=submission),
        "letter": current_letter(user),
        "submission": submission,
        "placement": placement,
        "allocation": placement.active_allocation if placement else None,
        "documents": Document.objects.filter(owner=user)[:5],
        "notifications": user.notifications.all()[:5],
        "logbook": logbook_services.progress(placement) if placement else None,
        "assessments": assessment_status_for(placement) if placement else None,
    })


def _supervisor_dashboard(request, template):
    placements = list(placements_visible_to(request.user).filter(status=PlacementStatus.ACTIVE))
    for p in placements:
        # Extra numbers shown in the "my students" table.
        p.pending_reviews = p.logbook_entries.filter(status=EntryStatus.SUBMITTED).count()
        p.overdue_weeks = len(logbook_services.missing_weeks(p))
        p.my_assessment = p.assessments.filter(assessor=request.user).first()
    return render(request, template, {
        "placements": placements,
        "pending_total": sum(p.pending_reviews for p in placements),
        "overdue_total": sum(1 for p in placements if p.overdue_weeks),
        "profile": getattr(request.user, "industry_profile", None),
        "notifications": request.user.notifications.all()[:5],
    })


@role_required(Role.ACADEMIC_SUPERVISOR)
def dashboard_academic(request):
    return _supervisor_dashboard(request, "core/dashboard_academic.html")


@role_required(Role.INDUSTRY_SUPERVISOR)
def dashboard_industry(request):
    return _supervisor_dashboard(request, "core/dashboard_industry.html")


@role_required(Role.COORDINATOR)
def dashboard_coordinator(request):
    """Placement verification comes first, then attachment management."""
    active_placements = Placement.objects.filter(status=PlacementStatus.ACTIVE)
    waiting = [SubmissionStatus.SUBMITTED, SubmissionStatus.UNDER_VERIFICATION]
    students = StudentProfile.objects.filter(user__is_active=True)
    stats = {
        "awaiting_verification": PlacementSubmission.objects.filter(status__in=waiting).count(),
        "resubmission_required": PlacementSubmission.objects.filter(status=SubmissionStatus.RESUBMISSION_REQUIRED).count(),
        # Active placements that have no active supervisor allocation yet.
        "unallocated": active_placements.exclude(allocations__is_active=True).count(),
        "students_without_placement": students.exclude(user__placement_submissions__placement__isnull=False).count(),
        "students_without_letter": students.exclude(user__introduction_letters__is_revoked=False)
        .exclude(user__placement_submissions__placement__isnull=False).count(),
        "letters_issued": IntroductionLetter.objects.filter(is_revoked=False).count(),
        "pending_documents": Document.objects.filter(status=DocumentStatus.PENDING, placement__isnull=False).count(),
        "active_placements": active_placements.count(),
        "completed_placements": Placement.objects.filter(status=PlacementStatus.COMPLETED).count(),
        # Computed in Python per placement - fine for a department-sized
        # number of placements, and it reuses the exact same overdue rule.
        "overdue_logbooks": sum(1 for p in active_placements if logbook_services.missing_weeks(p)),
    }
    by_status = dict(PlacementSubmission.objects.values_list("status").annotate(n=Count("id")))
    status_counts = [(label, value, by_status.get(value, 0)) for value, label in SubmissionStatus.choices]
    queue = (PlacementSubmission.objects.filter(status__in=waiting)
             .select_related("student__student_profile").order_by("submitted_at")[:6])
    return render(request, "core/dashboard_coordinator.html", {
        "stats": stats, "status_counts": status_counts, "recent": queue,
    })


@role_required(Role.ADMIN)
def dashboard_admin(request):
    counts = User.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        pending_password=Count("id", filter=Q(must_change_password=True, is_active=True)),
    )
    by_role = dict(User.objects.values_list("role").annotate(n=Count("id")))
    role_counts = [(label, by_role.get(value, 0)) for value, label in Role.choices]
    failed_logins = AuditLog.objects.filter(action="LOGIN_FAILED").count()
    placeholder_criteria = AssessmentCriterion.objects.filter(is_active=True, name__contains="[placeholder]").count()
    recent = AuditLog.objects.select_related("user")[:8]
    return render(request, "core/dashboard_admin.html", {
        "counts": counts, "role_counts": role_counts,
        "failed_logins": failed_logins, "recent": recent,
        "placeholder_criteria": placeholder_criteria, "settings": SystemSettings.load(),
        "programme_count": Programme.objects.count(), "department_count": Department.objects.count(),
    })


@role_required(Role.ADMIN)
def system_settings(request):
    settings_obj = SystemSettings.load()
    form = SystemSettingsForm(request.POST or None, instance=settings_obj)
    if request.method == "POST" and form.is_valid():
        form.save()
        log_action(request.user, "SETTINGS_UPDATED",
                   ", ".join(f"{f}={form.cleaned_data[f]}" for f in form.changed_data) or "no changes", request)
        messages.success(request, "System settings saved.")
        return redirect("core:settings")
    return render(request, "core/settings.html", {"form": form})


class AuditLogListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.ADMIN,)
    template_name = "core/audit_log.html"
    paginate_by = 25

    def get_queryset(self):
        qs = AuditLog.objects.select_related("user")
        q = self.request.GET.get("q", "").strip()
        action = self.request.GET.get("action", "")
        if q:
            qs = qs.filter(Q(user__username__icontains=q) | Q(object_description__icontains=q))
        if action:
            qs = qs.filter(action=action)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["actions"] = AuditLog.objects.order_by("action").values_list("action", flat=True).distinct()
        return ctx
