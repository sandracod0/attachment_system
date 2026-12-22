"""
python manage.py seed_demo

Fills the database with SYNTHETIC demo data (fictional people and
organisations) so the system can be demonstrated. It is safe to run more
than once: existing demo records are reused, not duplicated.

Every demo account uses the password printed at the end, and is marked as
not needing a password change so the demo flows smoothly.
Never run this on a production database.
"""

from datetime import timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.test.utils import override_settings
from django.utils import timezone

from accounts.models import Department, IndustrySupervisorProfile, Programme, Role, StudentProfile, User
from applications import services as app_services
from applications.models import Application, ApplicationStatus
from documents.models import Document, DocumentStatus, DocumentType
from organisations.models import Organisation
from assessments import services as assessment_services
from logbooks import services as logbook_services
from logbooks.models import LogbookEntry
from placements import services as placement_services
from placements.models import Placement

# A tiny but valid PDF, so demo documents can be downloaded and opened.
DEMO_PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 144]/Contents 4 0 R"
            b"/Resources<</Font<</F1 5 0 R>>>>>>endobj\n"
            b"4 0 obj<</Length 58>>stream\nBT /F1 14 Tf 20 70 Td (Synthetic demo document) Tj ET\nendstream endobj\n"
            b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")

DEMO_PASSWORD = "DemoPass#2026"

ORGANISATIONS = [
    ("Rift Valley Data Solutions Ltd", "Kenyatta Avenue, Nakuru", "Nakuru", "Grace Wanjiru", "0711000001"),
    ("Lakeside Agritech Cooperative", "Oginga Odinga Street, Kisumu", "Kisumu", "Peter Otieno", "0711000002"),
    ("Coastline Health Systems", "Moi Avenue, Mombasa", "Mombasa", "Amina Hassan", "0711000003"),
    ("Highlands County Revenue Office", "Kenyatta Road, Nyeri", "Nyeri", "Daniel Kariuki", "0711000004"),
]

# (username, first, last, role)
STAFF = [
    ("admin", "System", "Administrator", Role.ADMIN),
    ("coordinator", "Alice", "Mutua", Role.COORDINATOR),
    ("dr.kamau", "James", "Kamau", Role.ACADEMIC_SUPERVISOR),
    ("dr.achieng", "Mercy", "Achieng", Role.ACADEMIC_SUPERVISOR),
]

# (username, first, last, organisation index, position)
INDUSTRY = [
    ("isup.wanjiru", "Grace", "Wanjiru", 0, "ICT Manager"),
    ("isup.otieno", "Peter", "Otieno", 1, "Systems Lead"),
    ("isup.hassan", "Amina", "Hassan", 2, "Head of Informatics"),
]

# (department code, department name, [(programme code, programme name), ...])
ACADEMICS = [
    ("COMP", "Computer Science", [("BSC-CS", "BSc Computer Science"), ("BSC-SE", "BSc Software Engineering")]),
    ("IT", "Information Technology", [("BSC-IT", "BSc Information Technology")]),
]

# (registration number, first, last, programme, year)
STUDENTS = [
    ("S13/10001/22", "Brian", "Kiptoo", "BSc Computer Science", 3),
    ("S13/10002/22", "Faith", "Njeri", "BSc Computer Science", 3),
    ("S13/10003/22", "Kevin", "Omondi", "BSc Computer Science", 3),
    ("S11/10004/22", "Lucy", "Chebet", "BSc Information Technology", 3),
    ("S11/10005/22", "Samuel", "Mwangi", "BSc Information Technology", 3),
    ("S13/10006/21", "Diana", "Wairimu", "BSc Computer Science", 4),
]


class Command(BaseCommand):
    help = "Seed the database with synthetic demo data for every role."

    def _user(self, username, first, last, role):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "first_name": first, "last_name": last, "role": role,
                "email": f"{username.replace('/', '-')}@demo.example.com",
                "must_change_password": False,
            },
        )
        if created:
            user.set_password(DEMO_PASSWORD)
            if role == Role.ADMIN:
                user.is_superuser = True
            user.save()
        return user

    def handle(self, *args, **options):
        # Demo notifications would print dozens of emails; keep them in memory instead.
        with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
            with transaction.atomic():
                self._seed()

    def _seed(self):
        orgs = []
        for name, address, county, contact, phone in ORGANISATIONS:
            org, _ = Organisation.objects.get_or_create(
                name=name,
                defaults={
                    "address": address, "county": county, "contact_person": contact,
                    "email": f"info@{name.split()[0].lower()}.example.com", "phone": phone,
                },
            )
            orgs.append(org)

        for username, first, last, role in STAFF:
            self._user(username, first, last, role)

        for username, first, last, org_index, position in INDUSTRY:
            user = self._user(username, first, last, Role.INDUSTRY_SUPERVISOR)
            IndustrySupervisorProfile.objects.get_or_create(
                user=user, defaults={"organisation": orgs[org_index], "position": position},
            )

        programmes = {}
        for dept_code, dept_name, progs in ACADEMICS:
            dept, _ = Department.objects.get_or_create(code=dept_code, defaults={"name": dept_name})
            for code, name in progs:
                prog, _ = Programme.objects.get_or_create(name=name, defaults={"code": code, "department": dept})
                programmes[name] = prog

        for i, (reg, first, last, programme, year) in enumerate(STUDENTS, start=1):
            username = reg.lower().replace("/", "-")
            user = self._user(username, first, last, Role.STUDENT)
            StudentProfile.objects.get_or_create(
                user=user,
                defaults={"registration_number": reg, "programme": programmes[programme],
                          "year_of_study": year, "phone": f"07220000{i:02d}"},
            )

        self._seed_workflow(orgs)
        self._seed_logbooks_and_assessments()
        self.stdout.write(self.style.SUCCESS("Demo data ready (synthetic records only)."))
        self.stdout.write(f"Password for every demo account: {DEMO_PASSWORD}")
        self.stdout.write("Usernames: admin, coordinator, dr.kamau, dr.achieng, isup.wanjiru, "
                          "isup.otieno, isup.hassan, s13-10001-22 ... s13-10006-21")

    # ------------------------------------------------------------------
    # Applications, placements, allocations and documents (Increment 2).
    # Uses the real service functions so the data follows the same rules
    # (and creates the same notifications and audit entries) as the website.
    # ------------------------------------------------------------------
    def _doc(self, owner, doc_type, name, status=DocumentStatus.PENDING, coordinator=None, **target):
        doc = Document(owner=owner, document_type=doc_type, original_name=name, **target)
        doc.file.save(name, ContentFile(DEMO_PDF), save=False)
        if status != DocumentStatus.PENDING:
            doc.status, doc.verified_by, doc.verified_at = status, coordinator, timezone.now()
        doc.save()

    def _seed_workflow(self, orgs):
        # Keep the same order as the STUDENTS list above.
        students = [User.objects.get(username=reg.lower().replace("/", "-")) for reg, *_ in STUDENTS]
        if Application.objects.filter(student__in=students).exists():
            self.stdout.write("Demo applications already exist - skipped.")
            return
        coordinator = User.objects.get(username="coordinator")
        kamau = User.objects.get(username="dr.kamau")
        today = timezone.localdate()

        def new_app(student, org, start_offset_days, weeks=12):
            start = today + timedelta(days=start_offset_days)
            return Application.objects.create(
                student=student, organisation=org, proposed_start_date=start,
                proposed_end_date=start + timedelta(weeks=weeks))

        brian, faith, kevin, lucy, samuel, diana = students[:6]

        # 1. Brian: approved, placement running for 4 weeks, both supervisors allocated.
        app = new_app(brian, orgs[0], -28)
        self._doc(brian, DocumentType.INTRODUCTION_LETTER, "introduction_letter.pdf",
                  DocumentStatus.VERIFIED, coordinator, application=app)
        app_services.submit_application(app, student=brian)
        placement = app_services.decide_application(app, coordinator=coordinator, decision=ApplicationStatus.APPROVED)
        placement_services.allocate_supervisors(
            placement, academic_supervisor=kamau,
            industry_supervisor=User.objects.get(username="isup.wanjiru"), by=coordinator)
        self._doc(brian, DocumentType.ACCEPTANCE_LETTER, "acceptance_letter.pdf", placement=placement)

        # 2. Faith: approved, placement starts soon, supervisors NOT yet allocated.
        app = new_app(faith, orgs[1], 7, weeks=10)
        app_services.submit_application(app, student=faith)
        app_services.decide_application(app, coordinator=coordinator, decision=ApplicationStatus.APPROVED)

        # 3. Kevin: submitted, waiting for the coordinator.
        app = new_app(kevin, orgs[2], 21)
        self._doc(kevin, DocumentType.INTRODUCTION_LETTER, "kevin_intro_letter.pdf", application=app)
        app_services.submit_application(app, student=kevin)

        # 4. Lucy: returned for changes.
        app = new_app(lucy, orgs[0], 30, weeks=8)
        app_services.submit_application(app, student=lucy)
        app_services.decide_application(
            app, coordinator=coordinator, decision=ApplicationStatus.RETURNED,
            comment="Please upload your introduction letter and confirm a 12-week duration.")

        # 5. Samuel: still a draft.
        new_app(samuel, orgs[3], 45)

        # 6. Diana: rejected.
        app = new_app(diana, orgs[2], 14)
        app_services.submit_application(app, student=diana)
        app_services.decide_application(
            app, coordinator=coordinator, decision=ApplicationStatus.REJECTED,
            comment="The organisation has no vacancies this term. Please apply elsewhere.")
        self.stdout.write("Created demo applications, placements, allocations and documents.")

    # ------------------------------------------------------------------
    # Logbook entries, feedback and assessments (Increment 3) for Brian,
    # whose placement started four weeks ago.
    # ------------------------------------------------------------------
    def _seed_logbooks_and_assessments(self):
        placement = Placement.objects.filter(application__student__username="s13-10001-22").first()
        if placement is None or placement.logbook_entries.exists():
            return
        brian = placement.student
        kamau = User.objects.get(username="dr.kamau")
        wanjiru = User.objects.get(username="isup.wanjiru")
        weeks = [
            ("Orientation, met the ICT team, set up a development laptop and read the coding standards.",
             "Using Git in a team; the company's ticketing process.", "Getting network access took two days."),
            ("Fixed three bugs in the staff leave web app and wrote unit tests for them.",
             "Django testing; reading other people's code.", ""),
            ("Helped migrate a reporting database.", "SQL.", "Not sure what to write."),
            ("Started building a dashboard page for the sales team.", "Bootstrap layout; Chart planning.", ""),
        ]
        entries = []
        for number, (activities, skills, challenges) in enumerate(weeks, start=1):
            entries.append(LogbookEntry.objects.create(
                placement=placement, week_number=number, activities=activities,
                skills_gained=skills, challenges=challenges))
        # Week 1 approved, week 2 waiting for review, week 3 returned, week 4 still a draft.
        for entry in entries[:3]:
            logbook_services.submit_entry(entry, student=brian)
        logbook_services.review_entry(entries[0], reviewer=wanjiru, decision="approved",
                                      comment="Good start. Keep notes of the tools you set up.")
        logbook_services.review_entry(entries[2], reviewer=kamau, decision="returned",
                                      comment="Please describe what you did in the migration and what you learnt.")

        # Industry assessment submitted; academic assessment saved as a draft.
        industry = assessment_services.get_or_start(placement, wanjiru)
        criteria = list(assessment_services.active_criteria(industry.assessor_type))
        assessment_services.save_assessment(
            industry, assessor=wanjiru, submit=True, comments="Reliable and eager to learn.",
            scores={c.pk: round(c.max_marks * 0.8) for c in criteria})
        academic = assessment_services.get_or_start(placement, kamau)
        first = assessment_services.active_criteria(academic.assessor_type).first()
        assessment_services.save_assessment(academic, assessor=kamau, scores={first.pk: 24})
        self.stdout.write("Created demo logbook entries, feedback and assessments.")
