"""
Account views. Each view is short: it checks the role (decorator or mixin),
validates a form, and calls a function in services.py to do the work.
"""

import csv

from axes.utils import reset as axes_reset
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Prefetch, ProtectedError, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST
from django.views.generic import ListView

from core.audit import get_client_ip, log_action
from core.permissions import RoleRequiredMixin, role_required

from . import services
from .forms import (
    STUDENT_CSV_COLUMNS,
    DepartmentForm,
    IndustryProfileForm,
    LoginForm,
    OwnContactForm,
    ProgrammeForm,
    StudentImportForm,
    StudentProfileAdminForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
    UserCreateForm,
    UserEditForm,
)
from .models import Department, IndustrySupervisorProfile, Programme, Role, User


# ---------------------------------------------------------------------------
# Login, logout and password change (all users)
# ---------------------------------------------------------------------------
class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    """Django 5 only accepts POST for logout, which protects against
    a malicious page logging users out with a hidden link (CSRF)."""


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy("core:dashboard")

    def form_valid(self, form):
        response = super().form_valid(form)  # also keeps the user logged in
        services.complete_password_change(self.request.user, self.request)
        messages.success(self.request, "Your password has been changed.")
        return response


# ---------------------------------------------------------------------------
# Forgotten password (anyone): email a one-time link, never a password
# ---------------------------------------------------------------------------
LINK_CONTEXT = {"link_hours": settings.PASSWORD_LINK_HOURS}


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset_form.html"
    form_class = StyledPasswordResetForm
    email_template_name = "accounts/emails/password_reset_email.txt"
    subject_template_name = "accounts/emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")
    extra_email_context = {"site_name": settings.SITE_NAME, **LINK_CONTEXT}

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        if not services.password_reset_allowed(get_client_ip(self.request)):
            # Too many requests: send nothing, but show the same page as usual.
            log_action(None, "PASSWORD_RESET_THROTTLED", f"Reset requested for {email}", self.request)
            return redirect(self.success_url)
        log_action(None, "PASSWORD_RESET_REQUESTED", f"Reset requested for {email}", self.request)
        return super().form_valid(form)


class PasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = "accounts/password_reset_done.html"
    extra_context = LINK_CONTEXT


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:password_reset_complete")
    extra_context = LINK_CONTEXT

    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.user
        # The user chose their own password, so it is no longer temporary.
        services.complete_password_change(user, self.request)
        # Lift any failed-login lockout for this user: they proved they own the email.
        axes_reset(username=user.username)
        return response


class PasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = "accounts/password_reset_complete.html"


# ---------------------------------------------------------------------------
# My profile (all users)
# ---------------------------------------------------------------------------
def _own_profile(user):
    return getattr(user, "student_profile", None) or getattr(user, "industry_profile", None)


@login_required
def profile(request):
    return render(request, "accounts/profile.html", {"profile": _own_profile(request.user)})


@login_required
def profile_edit(request):
    user = request.user
    profile_obj = _own_profile(user)
    initial = {"email": user.email, "phone": getattr(profile_obj, "phone", "")}
    form = OwnContactForm(request.POST or None, user=user, initial=initial)
    if profile_obj is None:
        # Roles without a profile have no phone field to edit.
        del form.fields["phone"]
    if request.method == "POST" and form.is_valid():
        services.update_own_contact(
            user, email=form.cleaned_data["email"],
            phone=form.cleaned_data.get("phone", ""), request=request,
        )
        messages.success(request, "Your contact details were updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile_edit.html", {"form": form})


# ---------------------------------------------------------------------------
# User management (system administrator)
# ---------------------------------------------------------------------------
class UserListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.ADMIN,)
    template_name = "accounts/user_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = User.objects.select_related("student_profile").order_by("last_name", "first_name")
        q = self.request.GET.get("q", "").strip()
        role = self.request.GET.get("role", "")
        status = self.request.GET.get("status", "")
        if q:
            qs = qs.filter(
                Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q)
                | Q(email__icontains=q) | Q(student_profile__registration_number__icontains=q)
            )
        if role in Role.values:
            qs = qs.filter(role=role)
        if status == "active":
            qs = qs.filter(is_active=True)
        elif status == "inactive":
            qs = qs.filter(is_active=False)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["roles"] = Role.choices
        return ctx


def _create_account(request, allowed_roles, title, back_url):
    """Shared by the admin "new user" page and the coordinator's account pages."""
    allow_superuser = request.user.role == Role.ADMIN
    form = UserCreateForm(request.POST or None, allowed_roles=allowed_roles, allow_superuser=allow_superuser)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            user, temp_password = services.create_user(
                created_by=request.user, role=data["role"], username=data["username"],
                first_name=data["first_name"], last_name=data["last_name"], email=data["email"],
                profile_data=form.profile_data(), request=request,
                is_superuser=data.get("is_superuser", False),
            )
        except services.AccountError as exc:
            messages.error(request, str(exc))
            return render(request, "accounts/user_form.html", {
                "form": form, "title": title, "back_url": back_url, "is_create": True})
        # The temporary password is shown once, on this response only.
        # It is not put in a flash message, because messages are stored in
        # a cookie or the session.
        return render(request, "accounts/user_credentials.html", {
            "created": [(user, temp_password)], "back_url": back_url,
            "emails_printed": services.emails_are_only_printed(),
        })
    return render(request, "accounts/user_form.html", {
        "form": form, "title": title, "back_url": back_url, "is_create": True,
    })


@role_required(Role.ADMIN)
def user_create(request):
    return _create_account(request, None, "Create user account", reverse_lazy("accounts:user_list"))


@role_required(Role.ADMIN)
def user_edit(request, pk):
    target = get_object_or_404(User, pk=pk)
    form = UserEditForm(request.POST or None, instance=target, prefix="user")
    profile_form = None
    if hasattr(target, "student_profile"):
        profile_form = StudentProfileAdminForm(request.POST or None, instance=target.student_profile, prefix="profile")
    elif hasattr(target, "industry_profile"):
        profile_form = IndustryProfileForm(request.POST or None, instance=target.industry_profile, prefix="profile")

    if request.method == "POST":
        forms_ok = form.is_valid() and (profile_form is None or profile_form.is_valid())
        if forms_ok:
            form.save()
            if profile_form:
                profile_form.save()
            log_action(request.user, "USER_UPDATED", f"Updated '{target.username}'", request)
            messages.success(request, f"{target} was updated.")
            return redirect("accounts:user_list")
    return render(request, "accounts/user_form.html", {
        "form": form, "profile_form": profile_form, "target": target,
        "title": f"Edit {target}", "back_url": reverse_lazy("accounts:user_list"),
    })


@require_POST
@role_required(Role.ADMIN)
def user_toggle_active(request, pk):
    target = get_object_or_404(User, pk=pk)
    try:
        services.set_active(target=target, active=not target.is_active, by=request.user, request=request)
    except services.AccountError as exc:
        messages.error(request, str(exc))
    else:
        state = "activated" if target.is_active else "deactivated"
        messages.success(request, f"{target} was {state}.")
    return redirect("accounts:user_list")


@require_POST
@role_required(Role.ADMIN)
def user_reset_password(request, pk):
    target = get_object_or_404(User, pk=pk)
    temp_password = services.reset_password(target=target, by=request.user, request=request)
    return render(request, "accounts/user_credentials.html", {
        "created": [(target, temp_password)], "is_reset": True,
        "back_url": reverse_lazy("accounts:user_list"),
    })


def _accounts_home(user):
    """Where a coordinator or administrator goes back to after creating accounts."""
    return reverse_lazy("accounts:user_list") if user.role == Role.ADMIN else reverse_lazy("placements:students")


@role_required(Role.ADMIN, Role.COORDINATOR)
def student_import(request):
    form = StudentImportForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        result = services.import_students(form.cleaned_data["csv_file"], by=request.user, request=request)
        if result.ok:
            messages.success(request, f"{len(result.created)} students were imported.")
            return render(request, "accounts/user_credentials.html", {
                "created": result.created, "back_url": _accounts_home(request.user),
                "emails_printed": services.emails_are_only_printed(),
            })
        messages.error(request, "Nothing was imported. Please fix the rows listed below and try again.")
        return render(request, "accounts/student_import.html", {
            "form": StudentImportForm(), "errors": result.errors, "back_url": _accounts_home(request.user)})
    return render(request, "accounts/student_import.html", {
        "form": form, "columns": STUDENT_CSV_COLUMNS, "back_url": _accounts_home(request.user)})


@role_required(Role.ADMIN, Role.COORDINATOR)
def student_import_template(request):
    """Download an empty CSV with the right headers and one synthetic example row."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="student_import_template.csv"'
    writer = csv.writer(response)
    writer.writerow(STUDENT_CSV_COLUMNS)
    example = Programme.objects.filter(is_active=True).first()
    writer.writerow(["S13/00001/22", "Jane", "Example", "jane.example@example.com",
                     example.code if example else "BSC-CS", "3", "0712345678"])
    return response


# ---------------------------------------------------------------------------
# Industry supervisors (attachment coordinator)
# ---------------------------------------------------------------------------
class IndustrySupervisorListView(RoleRequiredMixin, ListView):
    allowed_roles = (Role.COORDINATOR,)
    template_name = "accounts/industry_supervisor_list.html"
    paginate_by = 15

    def get_queryset(self):
        qs = IndustrySupervisorProfile.objects.select_related("user", "organisation").order_by("user__last_name")
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
                | Q(user__email__icontains=q) | Q(organisation__name__icontains=q)
            )
        return qs


@role_required(Role.COORDINATOR)
def coordinator_account_create(request):
    """The coordinator creates student and supervisor accounts (not coordinators or administrators)."""
    return _create_account(
        request, services.CREATABLE_ROLES[Role.COORDINATOR], "Create account",
        reverse_lazy("placements:students"),
    )


@role_required(Role.COORDINATOR)
def industry_supervisor_create(request):
    return _create_account(
        request, [Role.INDUSTRY_SUPERVISOR], "Register industry supervisor",
        reverse_lazy("accounts:industry_supervisor_list"),
    )


# ---------------------------------------------------------------------------
# Departments and programmes (system administrator)
# ---------------------------------------------------------------------------
@role_required(Role.ADMIN)
def academics(request):
    """One page listing departments and the programmes in each."""
    departments = (Department.objects.annotate(programme_count=Count("programmes"))
                   .prefetch_related(Prefetch("programmes", queryset=Programme.objects.annotate(
                       student_count=Count("students")))))
    return render(request, "accounts/academics.html", {"departments": departments})


def _academic_form(request, *, model, form_class, pk, label):
    obj = get_object_or_404(model, pk=pk) if pk else None
    form = form_class(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        obj = form.save()
        log_action(request.user, f"{label.upper()}_SAVED", f"{label.title()} {obj.code}: {obj.name}", request)
        messages.success(request, f"'{obj.name}' was saved.")
        return redirect("accounts:academics")
    return render(request, "accounts/academic_form.html", {"form": form, "obj": obj, "label": label})


@role_required(Role.ADMIN)
def department_form(request, pk=None):
    return _academic_form(request, model=Department, form_class=DepartmentForm, pk=pk, label="department")


@role_required(Role.ADMIN)
def programme_form(request, pk=None):
    return _academic_form(request, model=Programme, form_class=ProgrammeForm, pk=pk, label="programme")


@require_POST
@role_required(Role.ADMIN)
def academic_delete(request, kind, pk):
    """Delete a department or programme. PROTECT foreign keys stop the delete
    while programmes or students still belong to it."""
    model = {"department": Department, "programme": Programme}.get(kind)
    if model is None:
        raise Http404
    obj = get_object_or_404(model, pk=pk)
    try:
        obj.delete()
    except ProtectedError:
        what = "programmes" if kind == "department" else "students"
        messages.error(request, f"'{obj.name}' still has {what}, so it cannot be deleted."
                       + (" Switch it off instead." if kind == "programme" else ""))
    else:
        log_action(request.user, f"{kind.upper()}_DELETED", f"{kind.title()} {obj.code}: {obj.name}", request)
        messages.success(request, f"'{obj.name}' was deleted.")
    return redirect("accounts:academics")
