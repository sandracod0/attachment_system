"""Helpers shared by the test suites."""

from accounts.models import IndustrySupervisorProfile, Role, StudentProfile, User
from organisations.models import Organisation

PASSWORD = "Str0ng-Test-Pass!"


def make_org(name="Test Org Ltd"):
    return Organisation.objects.create(
        name=name, address="1 Test Road", county="Nakuru",
        contact_person="Contact Person", email="org@example.com", phone="0711111111",
    )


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
            programme="BSc Computer Science", year_of_study=3,
        )
    elif role == Role.INDUSTRY_SUPERVISOR:
        IndustrySupervisorProfile.objects.create(
            user=user, organisation=profile.get("organisation") or make_org(f"Org {user.pk}"),
            position="Manager",
        )
    return user
