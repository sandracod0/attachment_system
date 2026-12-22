"""
Report queries. Each function takes the filter values and returns
(header, rows) so the same data feeds both the web page and the CSV file.
"""

from django.db.models import Count, Exists, OuterRef, Q

from accounts.models import StudentProfile
from applications.models import PlacementSubmission, SubmissionStatus
from applications.services import attachment_status
from assessments.services import status_for
from logbooks.services import progress
from placements.models import Placement, PlacementStatus, SupervisorAllocation


def _placements(status=None, organisation=None):
    qs = Placement.objects.select_related(
        "submission__student__student_profile", "submission__organisation").order_by(
        "submission__student__student_profile__registration_number")
    if status in PlacementStatus.values:
        qs = qs.filter(status=status)
    if organisation:
        qs = qs.filter(submission__organisation_id=organisation)
    return qs


def students_without_placement(programme="", year=""):
    has_placement = Exists(Placement.objects.filter(submission__student=OuterRef("user")))
    qs = (StudentProfile.objects.filter(user__is_active=True).annotate(has_placement=has_placement)
          .filter(has_placement=False).select_related("user", "programme").order_by("registration_number"))
    if programme:
        qs = qs.filter(Q(programme__name__icontains=programme) | Q(programme__code__icontains=programme))
    if year:
        qs = qs.filter(year_of_study=year)
    header = ["Reg. number", "Name", "Email", "Programme", "Year", "Attachment status"]
    rows = []
    for s in qs:
        rows.append([s.registration_number, s.user.get_full_name(), s.user.email, s.programme,
                     s.year_of_study, attachment_status(s.user)])
    return header, rows


def placements_without_supervisor(organisation="", include_partial=False):
    """Active placements with no active allocation (optionally also those missing
    only the industry supervisor)."""
    active = SupervisorAllocation.objects.filter(placement=OuterRef("pk"), is_active=True)
    qs = _placements(PlacementStatus.ACTIVE, organisation).annotate(
        allocated=Exists(active), has_industry=Exists(active.filter(industry_supervisor__isnull=False)))
    qs = qs.filter(Q(allocated=False) | Q(has_industry=False)) if include_partial else qs.filter(allocated=False)
    header = ["Reg. number", "Student", "Organisation", "Start", "End", "Academic supervisor", "Industry supervisor"]
    rows = []
    for p in qs:
        a = p.active_allocation
        rows.append([p.student.student_profile.registration_number, p.student.get_full_name(), p.organisation_name,
                     p.start_date, p.end_date, a.academic_supervisor.get_full_name() if a else "—",
                     a.industry_supervisor.get_full_name() if a and a.industry_supervisor else "—"])
    return header, rows


def logbook_status(status=PlacementStatus.ACTIVE, organisation="", overdue_only=False):
    header = ["Reg. number", "Student", "Organisation", "Weeks", "Due", "Approved", "Submitted",
              "Returned", "Draft", "Overdue", "Overdue weeks"]
    rows = []
    for p in _placements(status, organisation):
        pr = progress(p)
        if overdue_only and not pr["missing"]:
            continue
        rows.append([p.student.student_profile.registration_number, p.student.get_full_name(), p.organisation_name,
                     pr["total_weeks"], pr["due"], pr["approved"], pr["submitted"], pr["returned"], pr["draft"],
                     len(pr["missing"]), ", ".join(map(str, pr["missing"])) or "—"])
    return header, rows


def assessment_status(status="", organisation="", missing_only=False):
    labels = {"submitted": "Submitted", "in_progress": "In progress", "not_started": "Missing"}
    header = ["Reg. number", "Student", "Organisation", "Placement", "Academic", "Academic total",
              "Industry", "Industry total"]
    rows = []
    for p in _placements(status, organisation).prefetch_related("assessments"):
        st = status_for(p)
        complete = all(v["state"] == "submitted" for v in st.values())
        if missing_only and complete:
            continue
        totals = {k: (v["assessment"].total if v["state"] == "submitted" else "") for k, v in st.items()}
        rows.append([p.student.student_profile.registration_number, p.student.get_full_name(), p.organisation_name,
                     p.get_status_display(), labels[st["academic"]["state"]], totals["academic"],
                     labels[st["industry"]["state"]], totals["industry"]])
    return header, rows


def submission_status_counts(programme=""):
    """Placement submissions in each status, one row per programme, plus a total row."""
    statuses = list(SubmissionStatus.choices)
    qs = PlacementSubmission.objects.all()
    if programme:
        qs = qs.filter(Q(student__student_profile__programme__name__icontains=programme)
                       | Q(student__student_profile__programme__code__icontains=programme))
    annotations = {value: Count("id", filter=Q(status=value)) for value, _ in statuses}
    grouped = (qs.values("student__student_profile__programme__name").annotate(total=Count("id"), **annotations)
               .order_by("student__student_profile__programme__name"))
    header = ["Programme"] + [label for _, label in statuses] + ["Total"]
    rows = [[g["student__student_profile__programme__name"] or "—"] + [g[v] for v, _ in statuses] + [g["total"]]
            for g in grouped]
    if rows:
        rows.append(["All programmes"] + [sum(r[i] for r in rows) for i in range(1, len(header))])
    return header, rows


def supervisor_activity(role=""):
    """One row per supervisor: their students and how actively they follow them up."""
    from django.db.models import Max

    from accounts.models import Role, User
    from logbooks.models import LogbookEntry
    from placements.models import SupervisionActivity

    roles = [r for r in (Role.ACADEMIC_SUPERVISOR, Role.INDUSTRY_SUPERVISOR) if not role or r == role]
    supervisors = User.objects.filter(role__in=roles, is_active=True).order_by("role", "last_name", "first_name")
    header = ["Supervisor", "Role", "Current students", "Activities recorded", "Last activity",
              "Logbook entries reviewed", "Assessments submitted"]
    rows = []
    for s in supervisors:
        field = "academic_supervisor" if s.role == Role.ACADEMIC_SUPERVISOR else "industry_supervisor"
        students = SupervisorAllocation.objects.filter(is_active=True, **{field: s}).count()
        acts = SupervisionActivity.objects.filter(supervisor=s).aggregate(n=Count("id"), last=Max("activity_date"))
        reviewed = LogbookEntry.objects.filter(reviewed_by=s).count()
        assessed = s.assessments_given.filter(is_submitted=True).count()
        rows.append([s.get_full_name() or s.username, s.get_role_display(), students, acts["n"],
                     acts["last"] or "—", reviewed, assessed])
    return header, rows
