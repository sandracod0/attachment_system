"""
Turns "applications to an organisation chosen from a list" into "placement
submissions": the student types the organisation's details from their
acceptance letter. Existing rows are kept and converted:

- the organisation's name and address are copied from the linked record;
- drafts and returned applications become "resubmission required", so the
  student can correct them; submitted / approved / rejected keep their meaning.
"""

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

STATUS_MAP = {"draft": "resubmission_required", "returned": "resubmission_required"}
REVERSE_MAP = {"resubmission_required": "returned", "under_verification": "submitted"}


def convert(apps, schema_editor):
    Submission = apps.get_model("applications", "PlacementSubmission")
    for sub in Submission.objects.select_related("organisation"):
        if sub.organisation_id:
            sub.organisation_name = sub.organisation.name
            sub.organisation_address = sub.organisation.address
            sub.organisation_email = sub.organisation.email
            sub.organisation_phone = sub.organisation.phone
        sub.department = sub.department or "Not stated"
        sub.status = STATUS_MAP.get(sub.status, sub.status)
        # Only approved submissions keep the link to the internal organisation record.
        if sub.status != "approved":
            sub.organisation = None
        sub.save()


def unconvert(apps, schema_editor):
    Submission = apps.get_model("applications", "PlacementSubmission")
    Organisation = apps.get_model("organisations", "Organisation")
    for sub in Submission.objects.all():
        if sub.organisation_id is None:
            sub.organisation, _ = Organisation.objects.get_or_create(
                name=sub.organisation_name, defaults={"address": sub.organisation_address})
        sub.status = REVERSE_MAP.get(sub.status, sub.status)
        sub.save()


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0001_initial"),
        ("documents", "0002_introduction_letters"),
        ("organisations", "0003_organisation_optional_contact"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="application", name="application_end_after_start"),
        migrations.RenameModel("Application", "PlacementSubmission"),
        migrations.RenameField("placementsubmission", "proposed_start_date", "start_date"),
        migrations.RenameField("placementsubmission", "proposed_end_date", "end_date"),
        migrations.AddField("placementsubmission", "organisation_name",
                            models.CharField(default="", max_length=200, verbose_name="organisation / institution name")),
        migrations.AddField("placementsubmission", "organisation_address", models.CharField(default="", max_length=255)),
        migrations.AddField("placementsubmission", "organisation_email", models.EmailField(blank=True, max_length=254)),
        migrations.AddField("placementsubmission", "organisation_phone", models.CharField(blank=True, max_length=20)),
        migrations.AddField("placementsubmission", "department", models.CharField(default="", max_length=150)),
        migrations.AddField("placementsubmission", "position", models.CharField(blank=True, max_length=150)),
        migrations.AddField("placementsubmission", "verification_started_at", models.DateTimeField(blank=True, null=True)),
        migrations.AddField(
            "placementsubmission", "introduction_letter",
            models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                              related_name="submissions", to="documents.introductionletter"),
        ),
        migrations.AlterField(
            "placementsubmission", "status",
            models.CharField(db_index=True, default="submitted", max_length=30, choices=[
                ("submitted", "Placement letter submitted"), ("under_verification", "Under verification"),
                ("approved", "Approved"), ("rejected", "Rejected"),
                ("resubmission_required", "Resubmission required"),
                # Old values, still allowed until the data step below has run.
                ("draft", "Draft"), ("returned", "Returned for changes")]),
        ),
        migrations.AlterField(
            "placementsubmission", "organisation",
            models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                              related_name="submissions", to="organisations.organisation"),
        ),
        migrations.RunPython(convert, unconvert),
    ]
