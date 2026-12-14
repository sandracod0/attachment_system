"""
Kenyan phone numbers, handled in ONE place for every form and model.

People type numbers in many ways: "0712 345 678", "0103-123-811",
"+254 712 345 678", "254712345678", "(020) 234 5678". All of these are
valid, so we first clean the text (remove spaces, dashes, dots and brackets),
then check it, then store it in one standard local format: "0712345678".

Accepted: a leading 0, 254 or +254, followed by nine digits whose first
digit is 1-9. That covers mobile numbers (07.. and 01.., e.g. 0103123811)
and landlines (020 Nairobi, 051 Nakuru, ...).
"""

import re

from django import forms
from django.core.exceptions import ValidationError
from django.db import models

PHONE_HELP = "Kenyan number, e.g. 0712 345 678, 0110 123 456 or +254 712 345 678."
PHONE_ERROR = "Enter a valid Kenyan phone number, e.g. 0712 345 678, 0110 123 456 or +254 712 345 678."

_SEPARATORS = re.compile(r"[\s\-().]")
_PATTERN = re.compile(r"^(?:\+254|254|0)([1-9]\d{8})$")


def normalize_kenyan_phone(value):
    """Return the number as 0XXXXXXXXX, or raise ValidationError. Empty stays empty."""
    if value in (None, ""):
        return ""
    compact = _SEPARATORS.sub("", str(value))
    match = _PATTERN.match(compact)
    if not match:
        raise ValidationError(PHONE_ERROR, code="invalid_phone")
    return "0" + match.group(1)


def validate_kenyan_phone(value):
    """Model-level check (values reaching the database are already cleaned)."""
    normalize_kenyan_phone(value)


class KenyanPhoneFormField(forms.CharField):
    """A form field that accepts any common spelling and returns 0XXXXXXXXX."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 20)  # room for "+254 712 345 678"
        kwargs.setdefault("help_text", PHONE_HELP)
        kwargs.setdefault("widget", forms.TextInput(attrs={
            "type": "tel", "inputmode": "tel", "autocomplete": "tel", "placeholder": "0712 345 678",
        }))
        super().__init__(*args, **kwargs)

    def to_python(self, value):
        return normalize_kenyan_phone(super().to_python(value))


class KenyanPhoneField(models.CharField):
    """Model field: stores 0XXXXXXXXX and uses KenyanPhoneFormField in forms."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 13)
        super().__init__(*args, **kwargs)
        if validate_kenyan_phone not in self.validators:
            self.validators.append(validate_kenyan_phone)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs.pop("validators", None)  # added automatically
        return name, path, args, kwargs

    def formfield(self, **kwargs):
        return super().formfield(**{"form_class": KenyanPhoneFormField, "max_length": 20, **kwargs})
