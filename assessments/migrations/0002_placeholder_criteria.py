"""
Data migration: adds PLACEHOLDER assessment criteria so the system works
out of the box. They are clearly labelled and must be replaced with the
department's real criteria by the system administrator
(Administration → Assessment criteria).
"""

from django.db import migrations

PLACEHOLDERS = [
    # (name, max_marks, assessor_type, order)
    ("Technical competence", 30, "academic", 1),
    ("Quality of logbook", 20, "academic", 2),
    ("Professional conduct", 20, "academic", 3),
    ("Final report and presentation", 30, "academic", 4),
    ("Punctuality and attendance", 20, "industry", 1),
    ("Quality of work", 30, "industry", 2),
    ("Initiative and teamwork", 25, "industry", 3),
    ("Communication", 25, "industry", 4),
]
NOTE = "PLACEHOLDER - replace with department criteria"


def add_placeholders(apps, schema_editor):
    Criterion = apps.get_model("assessments", "AssessmentCriterion")
    for name, marks, kind, order in PLACEHOLDERS:
        Criterion.objects.get_or_create(
            name=f"{name} [placeholder]",
            assessor_type=kind,
            defaults={"max_marks": marks, "order": order, "description": NOTE},
        )


def remove_placeholders(apps, schema_editor):
    apps.get_model("assessments", "AssessmentCriterion").objects.filter(description=NOTE, scores__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("assessments", "0001_initial")]
    operations = [migrations.RunPython(add_placeholders, remove_placeholders)]
