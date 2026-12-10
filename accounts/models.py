"""
User accounts and role-specific profiles.

- User: Django's AbstractUser plus a `role` and a `must_change_password` flag.
- StudentProfile: extra details only students have.
- IndustrySupervisorProfile: links a workplace supervisor to an organisation.

Academic supervisors, coordinators and administrators need no extra fields
beyond those on User, so they have no profile model.
"""

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from core.constants import phone_validator


class Role(models.TextChoices):
    STUDENT = "student", "Student"
    ACADEMIC_SUPERVISOR = "academic_supervisor", "Academic supervisor"
    INDUSTRY_SUPERVISOR = "industry_supervisor", "Industry supervisor"
    COORDINATOR = "coordinator", "Attachment coordinator"
    ADMIN = "admin", "System administrator"


class AppUserManager(UserManager):
    """`createsuperuser` should produce a system administrator who does not
    have to change the password they just typed."""

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.ADMIN)
        extra_fields.setdefault("must_change_password", False)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    # Each person has exactly one role; permissions are decided from it.
    role = models.CharField(max_length=30, choices=Role.choices, default=Role.STUDENT, db_index=True)
    # True for accounts created with a temporary password (see core.middleware).
    must_change_password = models.BooleanField(default=True)
    # Unique email: it identifies the person and receives notifications.
    email = models.EmailField("email address", unique=True)

    objects = AppUserManager()

    REQUIRED_FIELDS = ["email"]

    class Meta:
        ordering = ["last_name", "first_name"]

    def save(self, *args, **kwargs):
        # Only system administrators may open Django's admin site.
        self.is_staff = self.role == Role.ADMIN or self.is_superuser
        super().save(*args, **kwargs)

    def __str__(self):
        return self.get_full_name() or self.username

    # Readable shortcuts used in templates and code: `user.is_student` etc.
    @property
    def is_student(self):
        return self.role == Role.STUDENT

    @property
    def is_academic_supervisor(self):
        return self.role == Role.ACADEMIC_SUPERVISOR

    @property
    def is_industry_supervisor(self):
        return self.role == Role.INDUSTRY_SUPERVISOR

    @property
    def is_coordinator(self):
        return self.role == Role.COORDINATOR

    @property
    def is_system_admin(self):
        return self.role == Role.ADMIN


registration_number_validator = RegexValidator(
    regex=r"^[A-Z0-9][A-Z0-9/\-]{2,29}$",
    message="Use capital letters, digits, '/' or '-' only, e.g. S13/12345/21.",
)


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    registration_number = models.CharField(
        max_length=30, unique=True, validators=[registration_number_validator]
    )
    programme = models.CharField(max_length=150)
    year_of_study = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(6)]
    )
    phone = models.CharField(max_length=13, blank=True, validators=[phone_validator])

    class Meta:
        ordering = ["registration_number"]

    def __str__(self):
        return f"{self.registration_number} - {self.user}"


class IndustrySupervisorProfile(models.Model):
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, related_name="industry_profile"
    )
    # PROTECT: an organisation cannot be deleted while supervisors belong to it.
    organisation = models.ForeignKey(
        "organisations.Organisation", on_delete=models.PROTECT, related_name="supervisors"
    )
    position = models.CharField(max_length=120)
    phone = models.CharField(max_length=13, blank=True, validators=[phone_validator])

    def __str__(self):
        return f"{self.user} ({self.organisation})"
