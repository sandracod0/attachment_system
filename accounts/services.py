"""
Business rules for accounts. Views call these functions; they never create
users or change passwords directly. Keeping the rules here means they are
applied the same way everywhere (web form, CSV import, seed command) and can
be tested without a browser.
"""

import logging
import re
import secrets
import string
from dataclasses import dataclass, field

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from core.audit import log_action

from .forms import StudentImportRowForm
from .models import IndustrySupervisorProfile, Role, StudentProfile, User

logger = logging.getLogger(__name__)


class AccountError(Exception):
    """Raised when an account action breaks a business rule."""


def generate_temporary_password(length=12):
    """
    Random password from the `secrets` module (cryptographically secure,
    unlike `random`). Guaranteed to contain a letter and a digit so it passes
    Django's password validators. Users must replace it at first login.
    """
    alphabet = string.ascii_letters + string.digits
    while True:
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isalpha() for c in pwd) and any(c.isdigit() for c in pwd):
            return pwd


def username_from_registration_number(reg_no):
    """S13/12345/21 -> s13-12345-21 (Django usernames cannot contain '/')."""
    return re.sub(r"[^a-z0-9\-]", "-", reg_no.lower())


def set_password_url(user):
    """A one-time link where the user chooses their own password.
    Built with Django's password-reset token: it expires after
    PASSWORD_LINK_HOURS and stops working once the password changes."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = reverse("accounts:password_reset_confirm", kwargs={"uidb64": uid, "token": token})
    return settings.SITE_URL + path


def emails_are_only_printed():
    """True while the console backend is used (development default): emails are
    printed in the server terminal instead of being sent."""
    return settings.EMAIL_BACKEND.endswith("console.EmailBackend")


def send_welcome_email(user):
    """
    Email the username and a set-your-password LINK. We deliberately do not
    email the password itself: email is stored in plain text in inboxes and
    can be forwarded, while the link works only once and expires.
    Returns True if the mail server accepted the email, False if it failed.
    A failure is logged but does not stop the account being created.
    """
    try:
        body = render_to_string("accounts/emails/welcome_email.txt", {
            "user": user, "site_name": settings.SITE_NAME,
            "set_password_url": set_password_url(user),
            "login_url": settings.SITE_URL + reverse("accounts:login"),
            "link_hours": settings.PASSWORD_LINK_HOURS,
        })
        send_mail(f"Your {settings.SITE_NAME} account", body, None, [user.email])
        return True
    except Exception:  # noqa: BLE001 - email problems must not break account creation
        logger.exception("Could not send welcome email to user %s", user.pk)
        return False


def password_reset_allowed(ip_address):
    """
    Simple throttle: at most PASSWORD_RESET_LIMIT_PER_HOUR reset emails per IP
    per hour, so nobody can flood a user's inbox. Uses Django's cache (in
    memory by default; use a shared cache such as Redis with several servers).
    """
    key = f"pwreset:{ip_address}"
    cache.add(key, 0, timeout=60 * 60)  # creates the counter only if missing
    try:
        count = cache.incr(key)
    except ValueError:  # the counter expired between add() and incr()
        cache.set(key, 1, timeout=60 * 60)
        count = 1
    return count <= settings.PASSWORD_RESET_LIMIT_PER_HOUR


# Who may create which kinds of account. Nobody can create a role above
# their own: a coordinator cannot make a coordinator or an administrator.
CREATABLE_ROLES = {
    Role.ADMIN: list(Role.values),
    Role.COORDINATOR: [Role.STUDENT, Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR],
}


@transaction.atomic
def create_user(*, created_by, role, first_name, last_name, username, email,
                profile_data=None, request=None, send_email=True, is_superuser=False):
    """
    Create a user (and their profile, if the role has one) with a temporary
    password. Returns (user, temporary_password).

    transaction.atomic means the user and profile are saved together or not
    at all - we never end up with a student who has no StudentProfile.
    """
    if role not in Role.values:
        raise AccountError("Unknown role.")
    if created_by is not None and role not in CREATABLE_ROLES.get(created_by.role, []):
        raise AccountError("You are not allowed to create this kind of account.")
    if is_superuser and (role != Role.ADMIN or created_by is None or created_by.role != Role.ADMIN):
        raise AccountError("Only a system administrator can create superuser accounts, and only for administrators.")
    temp_password = generate_temporary_password()
    user = User(
        username=username,
        email=email.lower(),
        first_name=first_name,
        last_name=last_name,
        role=role,
        must_change_password=True,
        is_superuser=is_superuser,
    )
    user.set_password(temp_password)  # stores a hash, never the plain text
    user.save()

    if role == Role.STUDENT:
        if not profile_data:
            raise AccountError("Student details are required.")
        StudentProfile.objects.create(user=user, **profile_data)
    elif role == Role.INDUSTRY_SUPERVISOR:
        if not profile_data:
            raise AccountError("Industry supervisor details are required.")
        IndustrySupervisorProfile.objects.create(user=user, **profile_data)

    log_action(created_by, "USER_CREATED", f"Created {user.get_role_display()} account '{user.username}'"
               + (" (superuser)" if is_superuser else ""), request)
    if send_email:
        # on_commit: only send the email once the account is really saved.
        # Runs once the account is really saved. The result is kept on the user
        # object so the page can say whether the email was sent.
        def _send():
            user.welcome_email_sent = send_welcome_email(user)
        transaction.on_commit(_send)
    return user, temp_password


def reset_password(*, target, by, request=None):
    """Give the user a new temporary password and force a change at next login."""
    temp_password = generate_temporary_password()
    target.set_password(temp_password)
    target.must_change_password = True
    target.save(update_fields=["password", "must_change_password"])
    log_action(by, "PASSWORD_RESET", f"Reset password for '{target.username}'", request)
    return temp_password


def set_active(*, target, active, by, request=None):
    """Activate or deactivate an account. We deactivate instead of deleting
    so that history (applications, logbooks, audit entries) is preserved."""
    if target.pk == by.pk and not active:
        raise AccountError("You cannot deactivate your own account.")
    target.is_active = active
    target.save(update_fields=["is_active"])
    action = "USER_ACTIVATED" if active else "USER_DEACTIVATED"
    log_action(by, action, f"{action.split('_')[1].title()} '{target.username}'", request)


def complete_password_change(user, request=None):
    """Called after a user successfully sets their own password."""
    if user.must_change_password:
        user.must_change_password = False
        user.save(update_fields=["must_change_password"])
    log_action(user, "PASSWORD_CHANGED", f"'{user.username}' changed their password", request)


def update_own_contact(user, *, email, phone, request=None):
    """A user updates their own email and (if they have a profile) phone."""
    user.email = email
    user.save(update_fields=["email"])
    profile = getattr(user, "student_profile", None) or getattr(user, "industry_profile", None)
    if profile is not None:
        profile.phone = phone
        profile.full_clean()
        profile.save(update_fields=["phone"])
    log_action(user, "PROFILE_UPDATED", f"'{user.username}' updated contact details", request)


# ---------------------------------------------------------------------------
# Bulk import
# ---------------------------------------------------------------------------
@dataclass
class ImportResult:
    created: list = field(default_factory=list)  # (user, temp_password) pairs
    errors: list = field(default_factory=list)   # (row_number, message) pairs

    @property
    def ok(self):
        return not self.errors


def import_students(rows, *, by, request=None):
    """
    Import students from a list of CSV rows (dicts).

    All-or-nothing: every row is validated first. If *any* row has a problem,
    nothing is saved and all problems are reported, so the administrator can
    fix the file and upload it again without creating duplicates.
    """
    result = ImportResult()
    seen_regs, seen_emails, cleaned_rows = set(), set(), []

    for number, row in enumerate(rows, start=2):  # row 1 is the header
        form = StudentImportRowForm(row)
        if not form.is_valid():
            for field_name, msgs in form.errors.items():
                result.errors.append((number, f"{field_name}: {' '.join(msgs)}"))
            continue
        data = form.cleaned_data
        reg, email = data["registration_number"], data["email"]
        username = username_from_registration_number(reg)
        if reg in seen_regs or StudentProfile.objects.filter(registration_number=reg).exists():
            result.errors.append((number, f"registration_number: {reg} already exists."))
        if email in seen_emails or User.objects.filter(email__iexact=email).exists():
            result.errors.append((number, f"email: {email} is already used."))
        if User.objects.filter(username=username).exists():
            result.errors.append((number, f"username: {username} already exists."))
        seen_regs.add(reg)
        seen_emails.add(email)
        cleaned_rows.append((data, username))

    if result.errors:
        return result

    with transaction.atomic():
        for data, username in cleaned_rows:
            user, pwd = create_user(
                created_by=by, role=Role.STUDENT, username=username,
                first_name=data["first_name"], last_name=data["last_name"], email=data["email"],
                profile_data={
                    "registration_number": data["registration_number"],
                    "programme": data["programme"],
                    "year_of_study": data["year_of_study"],
                    "phone": data["phone"],
                },
                request=request,
            )
            result.created.append((user, pwd))
        log_action(by, "STUDENTS_IMPORTED", f"Imported {len(cleaned_rows)} students from CSV", request)
    return result
