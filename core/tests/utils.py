"""Helpers shared by the test suites."""

from accounts.models import Department, IndustrySupervisorProfile, Programme, Role, StudentProfile, User
from organisations.models import Organisation

PASSWORD = "Str0ng-Test-Pass!"


def make_org(name="Test Org Ltd"):
    return Organisation.objects.create(
        name=name, address="1 Test Road", county="Nakuru",
        contact_person="Contact Person", email="org@example.com", phone="0711111111",
    )


def make_programme(code="CS", name="BSc Computer Science"):
    """The programme test students belong to (created once, then reused)."""
    dept, _ = Department.objects.get_or_create(code="COMP", defaults={"name": "Computer Science"})
    programme, _ = Programme.objects.get_or_create(code=code, defaults={"name": name, "department": dept})
    return programme


def make_user(role, username=None, must_change_password=False, **profile):
    username = username or f"{role}-{User.objects.count() + 1}"
    user = User.objects.create_user(
        username=username, password=PASSWORD, email=f"{username}@example.com",
        first_name="Test", last_name=username.title(), role=role,
        must_change_password=must_change_password,
    )
    if role == Role.STUDENT:
        StudentProfile.objects.create(
            user=user,
            registration_number=profile.get("registration_number", f"S13/{user.pk:05d}/22"),
            programme=make_programme(), year_of_study=3,
        )
    elif role == Role.INDUSTRY_SUPERVISOR:
        IndustrySupervisorProfile.objects.create(
            user=user, organisation=profile.get("organisation") or make_org(f"Org {user.pk}"),
            position="Manager",
        )
    return user


# ---------------------------------------------------------------------------
# Increment 2 helpers
# ---------------------------------------------------------------------------
import io  # noqa: E402
import itertools  # noqa: E402
import zipfile  # noqa: E402
from datetime import timedelta  # noqa: E402

from django.core.files.uploadedfile import SimpleUploadedFile  # noqa: E402
from django.utils import timezone  # noqa: E402


_org_numbers = itertools.count(1)


def make_application(student, organisation=None, status="draft", start_in_days=14, weeks=12):
    """Create an application directly in the given status (bypassing the workflow)."""
    from applications.models import Application
    start = timezone.localdate() + timedelta(days=start_in_days)
    return Application.objects.create(
        student=student, organisation=organisation or make_org(f"Org {next(_org_numbers)}"),
        proposed_start_date=start, proposed_end_date=start + timedelta(weeks=weeks), status=status,
    )


def make_placement(student, organisation=None):
    """An approved application plus its placement."""
    from placements.models import Placement
    app = make_application(student, organisation, status="approved")
    return Placement.objects.create(application=app, start_date=app.proposed_start_date,
                                    end_date=app.proposed_end_date)


# Smallest byte sequences that pass each magic-number check.
PDF_BYTES = b"%PDF-1.4\n%synthetic test file\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32


def docx_bytes(include_document_xml=True):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        if include_document_xml:
            archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


def upload(name, content, content_type):
    return SimpleUploadedFile(name, content, content_type=content_type)


def make_supervised_placement(student_username="stud", start_days_ago=28, weeks=12):
    """A running placement with an academic and an industry supervisor allocated.
    Returns (placement, academic_supervisor, industry_supervisor)."""
    from placements.models import Placement, SupervisorAllocation
    from accounts.models import Role
    org = make_org(f"Org {next(_org_numbers)}")
    student = make_user(Role.STUDENT, username=student_username)
    app = make_application(student, org, status="approved", start_in_days=-start_days_ago, weeks=weeks)
    placement = Placement.objects.create(application=app, start_date=app.proposed_start_date,
                                         end_date=app.proposed_end_date)
    academic = make_user(Role.ACADEMIC_SUPERVISOR, username=f"acad-{student_username}")
    industry = make_user(Role.INDUSTRY_SUPERVISOR, username=f"ind-{student_username}", organisation=org)
    SupervisorAllocation.objects.create(placement=placement, academic_supervisor=academic, industry_supervisor=industry)
    return placement, academic, industry
