"""
python manage.py seed_demo

Fills the database with SYNTHETIC demo data (fictional people and
organisations) so the system can be demonstrated. It is safe to run more
than once: existing demo records are reused, not duplicated.

Every demo account uses the password printed at the end, and is marked as
not needing a password change so the demo flows smoothly.
Never run this on a production database.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import IndustrySupervisorProfile, Role, StudentProfile, User
from organisations.models import Organisation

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

    @transaction.atomic
    def handle(self, *args, **options):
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

        for i, (reg, first, last, programme, year) in enumerate(STUDENTS, start=1):
            username = reg.lower().replace("/", "-")
            user = self._user(username, first, last, Role.STUDENT)
            StudentProfile.objects.get_or_create(
                user=user,
                defaults={"registration_number": reg, "programme": programme,
                          "year_of_study": year, "phone": f"07220000{i:02d}"},
            )

        self.stdout.write(self.style.SUCCESS("Demo data ready (synthetic records only)."))
        self.stdout.write(f"Password for every demo account: {DEMO_PASSWORD}")
        self.stdout.write("Usernames: admin, coordinator, dr.kamau, dr.achieng, isup.wanjiru, "
                          "isup.otieno, isup.hassan, s13-10001-22 ... s13-10006-21")
