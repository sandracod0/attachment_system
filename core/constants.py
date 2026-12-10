"""Shared constants and validators (Kenyan counties, phone number format)."""

from django.core.validators import RegexValidator

# Accepts 07XXXXXXXX, 01XXXXXXXX or +2547XXXXXXXX / +2541XXXXXXXX.
phone_validator = RegexValidator(
    regex=r"^(?:\+254|0)[17]\d{8}$",
    message="Enter a valid Kenyan phone number, e.g. 0712345678 or +254712345678.",
)

KENYAN_COUNTIES = [
    "Baringo", "Bomet", "Bungoma", "Busia", "Elgeyo-Marakwet", "Embu", "Garissa",
    "Homa Bay", "Isiolo", "Kajiado", "Kakamega", "Kericho", "Kiambu", "Kilifi",
    "Kirinyaga", "Kisii", "Kisumu", "Kitui", "Kwale", "Laikipia", "Lamu",
    "Machakos", "Makueni", "Mandera", "Marsabit", "Meru", "Migori", "Mombasa",
    "Murang'a", "Nairobi", "Nakuru", "Nandi", "Narok", "Nyamira", "Nyandarua",
    "Nyeri", "Samburu", "Siaya", "Taita-Taveta", "Tana River", "Tharaka-Nithi",
    "Trans Nzoia", "Turkana", "Uasin Gishu", "Vihiga", "Wajir", "West Pokot",
]
COUNTY_CHOICES = [(c, c) for c in KENYAN_COUNTIES]
