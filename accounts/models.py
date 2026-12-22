"""
User accounts and role-specific profiles.

- User: Django's AbstractUser plus a `role` and a `must_change_password` flag.
- StudentProfile: extra details only students have.
- IndustrySupervisorProfile: links a workplace supervisor to an organisation.
- Department / Programme: the university's academic structure. A student
  belongs to one programme, and its name appears on the introduction letter.

Academic supervisors, coordinators and administrators need no extra fields
beyond those on User, so they have no profile model.
"""

from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models

from core.phone import KenyanPhoneField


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


class Department(models.Model):
    """An academic department, e.g. Computer Science. Managed by the administrator."""

    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=20, unique=True, help_text="Short code, e.g. COMP.")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class Programme(models.Model):
    """A degree or diploma programme offered by a department.
    Its name is printed on the student's introduction letter."""

    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="programmes")
    name = models.CharField(max_length=150, unique=True, help_text="E.g. BSc Computer Science.")
    code = models.CharField(max_length=20, unique=True, help_text="Short code, e.g. BSC-CS.")
    # Programmes are switched off rather than deleted, so old records stay readable.
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


registration_number_validator = RegexValidator(
    regex=r"^[A-Z0-9][A-Z0-9/\-]{2,29}$",
    message="Use capital letters, digits, '/' or '-' only, e.g. S13/12345/21.",
)


class StudentProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="student_profile")
    registration_number = models.CharField(
        max_length=30, unique=True, validators=[registration_number_validator]
    )
    # PROTECT: a programme cannot be deleted while students belong to it.
    programme = models.ForeignKey(Programme, on_delete=models.PROTECT, related_name="students")
    year_of_study = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(6)]
    )
    phone = KenyanPhoneField(blank=True)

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
    phone = KenyanPhoneField(blank=True)

    def __str__(self):
        return f"{self.user} ({self.organisation})"
