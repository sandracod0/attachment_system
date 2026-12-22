"""Second half of the conversion: drop the old status values and the
temporary defaults, and add the date check under its new name."""

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [("applications", "0002_placement_submissions")]

    operations = [
        migrations.AlterField(
            "placementsubmission", "status",
            models.CharField(db_index=True, default="submitted", max_length=30, choices=[
                ("submitted", "Placement letter submitted"), ("under_verification", "Under verification"),
                ("approved", "Approved"), ("rejected", "Rejected"),
                ("resubmission_required", "Resubmission required")]),
        ),
        migrations.AlterField("placementsubmission", "organisation_name",
                              models.CharField(max_length=200, verbose_name="organisation / institution name")),
        migrations.AlterField("placementsubmission", "organisation_address",
                              models.CharField(help_text="Physical or postal address, including the town.", max_length=255)),
        migrations.AlterField("placementsubmission", "department",
                              models.CharField(help_text="The department or section you will work in.", max_length=150)),
        migrations.AddConstraint(
            "placementsubmission",
            models.CheckConstraint(condition=models.Q(end_date__gt=models.F("start_date")),
                                   name="submission_end_after_start"),
        ),
    ]
