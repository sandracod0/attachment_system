"""Report access, contents and CSV export."""

import csv
import io

from django.test import TestCase
from django.urls import reverse

from accounts.models import Role
from applications.models import SubmissionStatus
from core.models import AuditLog
from core.tests.utils import make_placement, make_submission, make_supervised_placement, make_user
from logbooks.models import LogbookEntry
from reports.csv_export import safe_cell
from reports.views import REPORTS


class ReportAccessTests(TestCase):
    def test_only_coordinator_and_admin(self):
        urls = [reverse("reports:index")] + [reverse("reports:report", args=[s]) for s in REPORTS]
        for role in Role.values:
            self.client.force_login(make_user(role, username=f"u-{role}"))
            for url in urls:
                with self.subTest(role=role, url=url):
                    expected = 200 if role in (Role.COORDINATOR, Role.ADMIN) else 403
                    self.assertEqual(self.client.get(url).status_code, expected)

    def test_unknown_report_is_404(self):
        self.client.force_login(make_user(Role.COORDINATOR, username="coord"))
        self.assertEqual(self.client.get(reverse("reports:report", args=["nope"])).status_code, 404)


class ReportContentTests(TestCase):
    def setUp(self):
        self.client.force_login(make_user(Role.COORDINATOR, username="coord"))
        # placed + supervised, started 4 weeks ago with no logbook entries -> overdue
        self.supervised, _, _ = make_supervised_placement("placed")
        # placed but no supervisors
        self.unallocated_student = make_user(Role.STUDENT, username="nosup")
        self.unallocated = make_placement(self.unallocated_student)
        # not placed
        self.unplaced = make_user(Role.STUDENT, username="unplaced")
        make_submission(self.unplaced, status=SubmissionStatus.SUBMITTED)

    def rows(self, slug, **params):
        return self.client.get(reverse("reports:report", args=[slug]), params).context["rows"]

    def test_students_without_placement(self):
        rows = self.rows("students-without-placement")
        self.assertEqual([r[0] for r in rows], [self.unplaced.student_profile.registration_number])
        self.assertEqual(rows[0][-1], "Placement letter submitted")

    def test_placements_without_supervisor(self):
        names = [r[1] for r in self.rows("placements-without-supervisor")]
        self.assertEqual(names, [self.unallocated_student.get_full_name()])

    def test_logbook_status_overdue_only(self):
        rows = self.rows("logbook-status", overdue_only="1")
        self.assertIn(self.supervised.student.get_full_name(), [r[1] for r in rows])
        for week in range(1, 4):
            LogbookEntry.objects.create(placement=self.supervised, week_number=week, activities="a",
                                        skills_gained="b", status="approved")
        rows = self.rows("logbook-status", overdue_only="1")
        self.assertNotIn(self.supervised.student.get_full_name(), [r[1] for r in rows])

    def test_assessment_status_lists_missing(self):
        rows = self.rows("assessment-status", missing_only="1")
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r[4] == "Missing" for r in rows))

    def test_submission_status_counts(self):
        header = self.client.get(reverse("reports:report", args=["submission-status"])).context["header"]
        rows = self.rows("submission-status")
        total_row = rows[-1]
        self.assertEqual(total_row[0], "All programmes")
        self.assertEqual(total_row[header.index("Approved")], 2)
        self.assertEqual(total_row[header.index("Placement letter submitted")], 1)
        self.assertEqual(total_row[-1], 3)

    def test_supervisor_activity(self):
        from placements.models import SupervisionActivity
        from django.utils import timezone
        allocation = self.supervised.active_allocation
        SupervisionActivity.objects.create(placement=self.supervised, supervisor=allocation.academic_supervisor,
                                           activity_date=timezone.localdate(), kind="phone_call", notes="Checked in.")
        rows = {r[0]: r for r in self.rows("supervisor-activity")}
        row = rows[allocation.academic_supervisor.get_full_name()]
        self.assertEqual(row[2], 1)  # current students
        self.assertEqual(row[3], 1)  # activities recorded

    def test_csv_export(self):
        response = self.client.get(reverse("reports:report", args=["students-without-placement"]), {"export": "csv"})
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8-sig")
        self.assertIn("attachment;", response["Content-Disposition"])
        rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
        self.assertEqual(rows[0][0], "Reg. number")
        self.assertEqual(len(rows), 2)
        self.assertTrue(AuditLog.objects.filter(action="REPORT_EXPORTED").exists())


class CsvSafetyTests(TestCase):
    def test_formula_cells_are_neutralised(self):
        for dangerous in ("=1+1", "+254700", "-2", "@SUM(A1)", "\tx"):
            with self.subTest(value=dangerous):
                self.assertTrue(safe_cell(dangerous).startswith("'"))
        self.assertEqual(safe_cell("Normal text"), "Normal text")
        self.assertEqual(safe_cell(None), "")
        self.assertEqual(safe_cell(42), "42")
