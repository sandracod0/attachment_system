"""
Application views.

Object-level security: student views always look the application up with
`student=request.user`. If a student types another student's application
number into the address bar, the lookup finds nothing and returns 404.
"""

from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from accounts.models import Role
from core.permissions import RoleRequiredMixin, role_required
from documents.forms import DocumentUploadForm
from placements.models import Placement

from . import services
from .forms import ApplicationForm, DecisionForm
from .models import Application, ApplicationStatus


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------
class MyApplicationListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.STUDENT,)
    template_name = "applications/my_list.html"
    paginate_by = 10

    def get_queryset(self):
        return Application.objects.filter(student=self.request.user).select_related("organisation")


@role_required(Role.STUDENT)
def application_form(request, pk=None):
    """Create a new draft (no pk) or edit an existing draft/returned application."""
    app = get_object_or_404(Application, pk=pk, student=request.user) if pk else None
    if app and not app.is_editable:
        messages.error(request, "This application can no longer be edited.")
        return redirect("applications:detail", pk=app.pk)
    form = ApplicationForm(request.POST or None, instance=app)
    if request.method == "POST" and form.is_valid():
        try:
            app = services.save_application(form, student=request.user, request=request)
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            messages.success(request, "Application saved. Upload your documents, then submit it when ready.")
            return redirect("applications:detail", pk=app.pk)
    return render(request, "applications/application_form.html", {"form": form, "app": app})


@role_required(Role.STUDENT)
def application_detail(request, pk):
    app = get_object_or_404(Application.objects.select_related("organisation"), pk=pk, student=request.user)
    return render(request, "applications/application_detail.html", {
        "app": app,
        "documents": app.documents.all(),
        "upload_form": DocumentUploadForm(for_placement=False) if app.status != ApplicationStatus.REJECTED else None,
        "placement": getattr(app, "placement", None),
    })


@require_POST
@role_required(Role.STUDENT)
def application_submit(request, pk):
    app = get_object_or_404(Application, pk=pk, student=request.user)
    try:
        services.submit_application(app, student=request.user, request=request)
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Your application was submitted to the attachment coordinator.")
    return redirect("applications:detail", pk=pk)


@require_POST
@role_required(Role.STUDENT)
def application_delete(request, pk):
    app = get_object_or_404(Application, pk=pk, student=request.user)
    try:
        services.delete_draft(app, student=request.user, request=request)
    except services.WorkflowError as exc:
        messages.error(request, str(exc))
        return redirect("applications:detail", pk=pk)
    messages.success(request, "The draft was deleted.")
    return redirect("applications:mine")


# ---------------------------------------------------------------------------
# Attachment coordinator
# ---------------------------------------------------------------------------
class ApplicationReviewListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "applications/review_list.html"
    paginate_by = 15

    def get_queryset(self):
        # Coordinators never see other students' unsent drafts.
        qs = (Application.objects.exclude(status=ApplicationStatus.DRAFT)
              .select_related("student__student_profile", "organisation"))
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "")
        if q:
            qs = qs.filter(
                Q(student__first_name__icontains=q) | Q(student__last_name__icontains=q)
                | Q(student__student_profile__registration_number__icontains=q)
                | Q(organisation__name__icontains=q)
            )
        if status in ApplicationStatus.values:
            qs = qs.filter(status=status)
        return qs.order_by("-submitted_at")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["statuses"] = [c for c in ApplicationStatus.choices if c[0] != ApplicationStatus.DRAFT]
        return ctx


@role_required(Role.COORDINATOR)
def application_review(request, pk):
    app = get_object_or_404(
        Application.objects.exclude(status=ApplicationStatus.DRAFT)
        .select_related("student__student_profile", "organisation"), pk=pk,
    )
    form = DecisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            placement = services.decide_application(
                app, coordinator=request.user, decision=form.cleaned_data["decision"],
                comment=form.cleaned_data["comment"], request=request,
            )
        except services.WorkflowError as exc:
            messages.error(request, str(exc))
        else:
            if placement:
                messages.success(request, "Application approved and placement created. Now allocate supervisors.")
                return redirect("placements:detail", pk=placement.pk)
            messages.success(request, "Your decision was saved and the student was notified.")
            return redirect("applications:review_list")
    return render(request, "applications/review_detail.html", {
        "app": app, "form": form, "documents": app.documents.all(),
        "other_applications": Application.objects.filter(student=app.student).exclude(pk=app.pk)
        .exclude(status=ApplicationStatus.DRAFT).select_related("organisation"),
        # Shown as a warning only: approving another application is still allowed.
        "existing_placements": Placement.objects.filter(application__student=app.student)
        .exclude(application=app).select_related("application__organisation"),
    })
