"""
Reports for the attachment coordinator and the system administrator.

Each report is a filtered table on screen; adding ?export=csv to the same
address downloads exactly the same rows as a CSV file.
"""

from django.http import Http404
from django.shortcuts import render

from accounts.models import Role
from core.audit import log_action
from core.permissions import role_required
from organisations.models import Organisation
from placements.models import PlacementStatus

from . import services
from .csv_export import csv_response

REPORTS = {
    "students-without-placement": {
        "title": "Students without a placement", "icon": "bi-mortarboard",
        "description": "Active students who do not have an approved placement yet.",
        "filters": ["programme", "year"],
    },
    "placements-without-supervisor": {
        "title": "Placements without a supervisor", "icon": "bi-person-exclamation",
        "description": "Active placements that still need supervisors allocated.",
        "filters": ["organisation", "include_partial"],
    },
    "logbook-status": {
        "title": "Logbook submission status", "icon": "bi-journal-check",
        "description": "Weekly logbook progress for each student, including overdue weeks.",
        "filters": ["placement_status", "organisation", "overdue_only"],
    },
    "assessment-status": {
        "title": "Assessments completed or missing", "icon": "bi-clipboard-data",
        "description": "Academic and industry assessments for each placement.",
        "filters": ["placement_status", "organisation", "missing_only"],
    },
    "supervisor-activity": {
        "title": "Supervisor activity", "icon": "bi-clipboard2-pulse",
        "description": "Students per supervisor, recorded supervision activities, logbook reviews and assessments.",
        "filters": ["supervisor_role"],
    },
    "submission-status": {
        "title": "Placement verification status", "icon": "bi-bar-chart",
        "description": "How many placement submissions are in each status, by programme.",
        "filters": ["programme"],
    },
}


def _run(slug, g):
    if slug == "supervisor-activity":
        return services.supervisor_activity(g.get("supervisor_role", ""))
    if slug == "submission-status":
        return services.submission_status_counts(g.get("programme", "").strip())
    if slug == "students-without-placement":
        year = g.get("year", "")
        return services.students_without_placement(g.get("programme", "").strip(), year if year.isdigit() else "")
    org = g.get("organisation", "")
    org = org if org.isdigit() else ""
    if slug == "placements-without-supervisor":
        return services.placements_without_supervisor(org, include_partial=g.get("include_partial") == "1")
    if slug == "logbook-status":
        return services.logbook_status(g.get("placement_status", PlacementStatus.ACTIVE), org,
                                       overdue_only=g.get("overdue_only") == "1")
    if slug == "assessment-status":
        return services.assessment_status(g.get("placement_status", ""), org, missing_only=g.get("missing_only") == "1")
    return services.submission_status_counts(g.get("programme", "").strip())


@role_required(Role.COORDINATOR, Role.ADMIN)
def index(request):
    return render(request, "reports/index.html", {"reports": REPORTS})


@role_required(Role.COORDINATOR, Role.ADMIN)
def report(request, slug):
    if slug not in REPORTS:
        raise Http404
    meta = REPORTS[slug]
    header, rows = _run(slug, request.GET)
    if request.GET.get("export") == "csv":
        log_action(request.user, "REPORT_EXPORTED", f"{meta['title']} ({len(rows)} rows)", request)
        return csv_response(slug, header, rows)
    return render(request, "reports/report.html", {
        "slug": slug, "meta": meta, "header": header, "rows": rows,
        "organisations": Organisation.objects.order_by("name"),
        "placement_statuses": PlacementStatus.choices,
        "default_placement_status": PlacementStatus.ACTIVE if slug == "logbook-status" else "",
    })
