"""
Forms for logging in, changing passwords, managing users and importing
students. Validation lives here (field formats) and in services.py
(business rules such as "usernames are unique").
"""

import csv
import io

from django import forms
from django.db.models import Q
from django.contrib.auth.forms import (
    AuthenticationForm, PasswordChangeForm, PasswordResetForm, SetPasswordForm,
)

from core.forms import BootstrapFormMixin
from core.phone import KenyanPhoneFormField
from organisations.models import Organisation

from .models import (
    Department, IndustrySupervisorProfile, Programme, Role, StudentProfile, User, registration_number_validator,
)

MAX_CSV_SIZE = 1 * 1024 * 1024  # 1 MB is plenty for a few thousand students

# Columns the bulk-import CSV must contain (see the downloadable template).
STUDENT_CSV_COLUMNS = [
    "registration_number", "first_name", "last_name", "email",
    "programme", "year_of_study", "phone",
]


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    """Django's login form, styled with Bootstrap, with a friendlier error.

    The same message is shown for a wrong username, a wrong password or an
    inactive account, so the page never reveals which usernames exist."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "The username or password is incorrect. Please check both and try again.",
        "inactive": "The username or password is incorrect. Please check both and try again.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs.update({
            "autocomplete": "username", "autofocus": True, "autocapitalize": "none", "spellcheck": "false",
        })
        self.fields["password"].widget.attrs.update({"autocomplete": "current-password"})


class StyledPasswordChangeForm(BootstrapFormMixin, PasswordChangeForm):
    pass


class StyledPasswordResetForm(BootstrapFormMixin, PasswordResetForm):
    """Ask for an email address. Django only emails ACTIVE users whose email
    matches, and the page looks the same either way (no account discovery)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].widget.attrs.update({"autocomplete": "email", "autofocus": True})


class StyledSetPasswordForm(BootstrapFormMixin, SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("new_password1", "new_password2"):
            self.fields[name].widget.attrs["autocomplete"] = "new-password"


class UserCreateForm(BootstrapFormMixin, forms.ModelForm):
    """
    One form for creating any kind of account. Role-specific fields
    (student details, industry supervisor details) are shown or hidden by
    a small script in the template, and required here only for that role.
    """

    # Student-only fields
    registration_number = forms.CharField(
        required=False, max_length=30, validators=[registration_number_validator],
        help_text="E.g. S13/12345/21",
    )
    programme = forms.ModelChoiceField(queryset=Programme.objects.filter(is_active=True), required=False)
    year_of_study = forms.IntegerField(required=False, min_value=1, max_value=6)
    # Industry-supervisor-only fields
    organisation = forms.ModelChoiceField(queryset=Organisation.objects.all(), required=False)
    position = forms.CharField(required=False, max_length=120)
    # Shared by both profiles
    phone = KenyanPhoneFormField(required=False)
    # Administrator accounts only, and only offered to a system administrator.
    is_superuser = forms.BooleanField(
        required=False, label="Superuser (full access to everything, including the Django admin site)",
        help_text="Give this only to people who must manage the whole system.")

    STUDENT_FIELDS = ("registration_number", "programme", "year_of_study")
    INDUSTRY_FIELDS = ("organisation", "position")

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email", "role"]

    def __init__(self, *args, allowed_roles=None, allow_superuser=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not allow_superuser:
            del self.fields["is_superuser"]
        for name in ("first_name", "last_name", "email"):
            self.fields[name].required = True
        if allowed_roles:
            # e.g. the coordinator may only create industry supervisors.
            self.fields["role"].choices = [c for c in Role.choices if c[0] in allowed_roles]
            if len(allowed_roles) == 1:
                self.fields["role"].initial = allowed_roles[0]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Another account already uses this email address.")
        return email

    def clean_registration_number(self):
        reg = (self.cleaned_data.get("registration_number") or "").strip().upper()
        if reg and StudentProfile.objects.filter(registration_number=reg).exists():
            raise forms.ValidationError("A student with this registration number already exists.")
        return reg

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        required = ()
        if role == Role.STUDENT:
            required = self.STUDENT_FIELDS
        elif role == Role.INDUSTRY_SUPERVISOR:
            required = self.INDUSTRY_FIELDS
        for name in required:
            if cleaned.get(name) in (None, ""):
                self.add_error(name, "This field is required for this role.")
        if cleaned.get("is_superuser") and role != Role.ADMIN:
            self.add_error("is_superuser", "Only system administrator accounts can be superusers.")
        return cleaned

    def profile_data(self):
        """Return the role-specific profile values as a dict (or None)."""
        data = self.cleaned_data
        if data["role"] == Role.STUDENT:
            return {
                "registration_number": data["registration_number"],
                "programme": data["programme"],
                "year_of_study": data["year_of_study"],
                "phone": data["phone"],
            }
        if data["role"] == Role.INDUSTRY_SUPERVISOR:
            return {
                "organisation": data["organisation"],
                "position": data["position"],
                "phone": data["phone"],
            }
        return None


class UserEditForm(BootstrapFormMixin, forms.ModelForm):
    """Administrator edits basic account details. The role is fixed once
    an account exists (changing it would leave orphaned profile data)."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]


class StudentProfileAdminForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = StudentProfile
        fields = ["registration_number", "programme", "year_of_study", "phone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Offer active programmes, plus the student's current one even if it was switched off.
        current = self.instance.programme_id if self.instance.pk else None
        self.fields["programme"].queryset = Programme.objects.filter(
            Q(is_active=True) | Q(pk=current))

    def clean_registration_number(self):
        return self.cleaned_data["registration_number"].strip().upper()


class IndustryProfileForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = IndustrySupervisorProfile
        fields = ["organisation", "position", "phone"]


class OwnContactForm(BootstrapFormMixin, forms.Form):
    """What a user may change about themselves: email and phone number.
    Names, registration numbers and roles are managed by the office."""

    email = forms.EmailField()
    phone = KenyanPhoneFormField(required=False)

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.user.pk).exists():
            raise forms.ValidationError("Another account already uses this email address.")
        return email


class StudentImportForm(BootstrapFormMixin, forms.Form):
    """Upload form for the bulk student import."""

    csv_file = forms.FileField(
        label="CSV file",
        help_text="Use the template. Maximum size 1 MB.",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}),
    )

    def clean_csv_file(self):
        f = self.cleaned_data["csv_file"]
        if not f.name.lower().endswith(".csv"):
            raise forms.ValidationError("Please upload a .csv file.")
        if f.size > MAX_CSV_SIZE:
            raise forms.ValidationError("The file is larger than 1 MB.")
        try:
            # utf-8-sig also accepts files saved by Excel (which adds a BOM).
            text = f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            raise forms.ValidationError("The file must be saved as UTF-8 CSV.")
        reader = csv.DictReader(io.StringIO(text))
        missing = set(STUDENT_CSV_COLUMNS) - set(reader.fieldnames or [])
        if missing:
            raise forms.ValidationError(f"Missing column(s): {', '.join(sorted(missing))}.")
        rows = list(reader)
        if not rows:
            raise forms.ValidationError("The file contains no student rows.")
        return rows  # the view receives a list of dicts, one per student


class StudentImportRowForm(forms.Form):
    """Validates one CSV row with the same rules as the single-user form."""

    registration_number = forms.CharField(max_length=30, validators=[registration_number_validator])
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    programme = forms.CharField(max_length=150, help_text="Programme code or full name, e.g. BSC-CS.")
    year_of_study = forms.IntegerField(min_value=1, max_value=6)
    phone = KenyanPhoneFormField(required=False)

    def clean_programme(self):
        value = self.cleaned_data["programme"].strip()
        programme = Programme.objects.filter(is_active=True).filter(
            Q(code__iexact=value) | Q(name__iexact=value)).first()
        if programme is None:
            raise forms.ValidationError(f"No active programme with code or name '{value}'.")
        return programme

    def __init__(self, data, *args, **kwargs):
        # Normalise before validating: trim spaces, upper-case reg numbers.
        data = {k: (v or "").strip() for k, v in data.items() if k}
        data["registration_number"] = data.get("registration_number", "").upper()
        data["email"] = data.get("email", "").lower()
        super().__init__(data, *args, **kwargs)


class DepartmentForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Department
        fields = ["name", "code"]

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class ProgrammeForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Programme
        fields = ["name", "code", "department", "is_active"]
        labels = {"is_active": "Active (students can be added to it)"}

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()
