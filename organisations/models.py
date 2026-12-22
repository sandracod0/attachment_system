"""
The university's internal records of host organisations.

Students do NOT choose from this list: they find placements themselves and
type the organisation's details on their placement submission. When the
coordinator approves a submission, it is linked to the matching record here
(one is created if needed). Industry supervisors and reports use these records.
"""

from django.db import models

from core.constants import COUNTY_CHOICES
from core.phone import KenyanPhoneField
from core.models import TimeStampedModel


class Organisation(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    address = models.CharField(max_length=255)
    # Filled in later by the coordinator if the student's submission did not include them.
    county = models.CharField(max_length=40, choices=COUNTY_CHOICES, blank=True)
    contact_person = models.CharField(max_length=120, blank=True)
    email = models.EmailField(blank=True)
    phone = KenyanPhoneField(blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
