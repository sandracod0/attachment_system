"""Organisations (companies, NGOs, government bodies) that host students."""

from django.db import models

from core.constants import COUNTY_CHOICES, phone_validator
from core.models import TimeStampedModel


class Organisation(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    address = models.CharField(max_length=255)
    county = models.CharField(max_length=40, choices=COUNTY_CHOICES)
    contact_person = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=13, validators=[phone_validator])

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name
