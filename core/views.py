"""
Core views: the home redirect, one dashboard per role, and the audit log.

`dashboard` looks at the user's role and redirects to the right page, so
every role has a single "Home" link in the navigation bar.
"""

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import redirect, render
from django.views.generic import ListView

from accounts.models import Role, User
from organisations.models import Organisation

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
    # Application status and logbook progress are added in Increments 2 and 3.
    profile = getattr(request.user, "student_profile", None)
    return render(request, "core/dashboard_student.html", {"profile": profile})


@role_required(Role.ACADEMIC_SUPERVISOR)
def dashboard_academic(request):
    return render(request, "core/dashboard_academic.html")


@role_required(Role.INDUSTRY_SUPERVISOR)
def dashboard_industry(request):
    profile = getattr(request.user, "industry_profile", None)
    return render(request, "core/dashboard_industry.html", {"profile": profile})


@role_required(Role.COORDINATOR)
def dashboard_coordinator(request):
    stats = {
        "students": User.objects.filter(role=Role.STUDENT, is_active=True).count(),
        "organisations": Organisation.objects.count(),
        "industry_supervisors": User.objects.filter(role=Role.INDUSTRY_SUPERVISOR, is_active=True).count(),
        "academic_supervisors": User.objects.filter(role=Role.ACADEMIC_SUPERVISOR, is_active=True).count(),
    }
    return render(request, "core/dashboard_coordinator.html", {"stats": stats})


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
