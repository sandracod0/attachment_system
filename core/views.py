"""
Core views: the home redirect, one dashboard per role, and the audit log.

`dashboard` looks at the user's role and redirects to the right page, so
every role has a single "Home" link in the navigation bar.
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.generic import ListView

from accounts.models import Role, StudentProfile, User
from applications.models import Application, ApplicationStatus
from documents.models import Document, DocumentStatus
from organisations.models import Organisation
from placements.models import Placement, PlacementStatus
from placements.services import placements_visible_to

from .models import AuditLog
from .permissions import RoleRequiredMixin, role_required

DASHBOARD_FOR_ROLE = {
    Role.STUDENT: "core:dashboard_student",
    Role.ACADEMIC_SUPERVISOR: "core:dashboard_academic",
    Role.INDUSTRY_SUPERVISOR: "core:dashboard_industry",
    Role.COORDINATOR: "core:dashboard_coordinator",
    Role.ADMIN: "core:dashboard_admin",
}


def home(request):
    if request.user.is_authenticated:
        return redirect("core:dashboard")
    return redirect("accounts:login")


@login_required
def dashboard(request):
    return redirect(DASHBOARD_FOR_ROLE[request.user.role])


@role_required(Role.STUDENT)
def dashboard_student(request):
    user = request.user
    profile = getattr(user, "student_profile", None)
    application = Application.objects.filter(student=user).select_related("organisation").first()
    placement = placements_visible_to(user).order_by("-start_date").first()
    return render(request, "core/dashboard_student.html", {
        "profile": profile,
        "application": application,
        "application_count": Application.objects.filter(student=user).count(),
        "placement": placement,
        "allocation": placement.active_allocation if placement else None,
        "documents": Document.objects.filter(owner=user)[:5],
        "notifications": user.notifications.all()[:5],
        # Logbook progress is added in Increment 3.
    })


def _supervisor_dashboard(request, template):
    placements = placements_visible_to(request.user).filter(status=PlacementStatus.ACTIVE)
    return render(request, template, {
        "placements": placements,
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
    active_placements = Placement.objects.filter(status=PlacementStatus.ACTIVE)
    stats = {
        "pending_applications": Application.objects.filter(status=ApplicationStatus.SUBMITTED).count(),
        # Active placements that have no active supervisor allocation yet.
        "unallocated": active_placements.exclude(allocations__is_active=True).count(),
        "students_without_placement": StudentProfile.objects.filter(user__is_active=True)
        .exclude(user__applications__placement__isnull=False).count(),
        "pending_documents": Document.objects.filter(status=DocumentStatus.PENDING).count(),
        "active_placements": active_placements.count(),
        "organisations": Organisation.objects.count(),
        # Overdue logbooks are counted in Increment 3.
    }
    by_status = dict(Application.objects.exclude(status=ApplicationStatus.DRAFT)
                     .values_list("status").annotate(n=Count("id")))
    status_counts = [(label, value, by_status.get(value, 0))
                     for value, label in ApplicationStatus.choices if value != ApplicationStatus.DRAFT]
    recent = (Application.objects.filter(status=ApplicationStatus.SUBMITTED)
              .select_related("student__student_profile", "organisation").order_by("submitted_at")[:6])
    return render(request, "core/dashboard_coordinator.html", {
        "stats": stats, "status_counts": status_counts, "recent": recent,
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
    recent = AuditLog.objects.select_related("user")[:8]
    return render(request, "core/dashboard_admin.html", {
        "counts": counts, "role_counts": role_counts,
        "failed_logins": failed_logins, "recent": recent,
    })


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
