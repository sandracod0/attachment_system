"""Organisations (companies, NGOs, government bodies) that host students."""

from django.db import models

from core.constants import COUNTY_CHOICES
from core.phone import KenyanPhoneField
from core.models import TimeStampedModel


class Organisation(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    address = models.CharField(max_length=255)
    county = models.CharField(max_length=40, choices=COUNTY_CHOICES)
    contact_person = models.CharField(max_length=120)
    email = models.EmailField()
    phone = KenyanPhoneField()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
