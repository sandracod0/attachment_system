"""Contact details become optional: records are now created when a placement
submission is approved, and the coordinator completes them later."""

import core.phone
from django.db import migrations, models

import core.constants


class Migration(migrations.Migration):

    dependencies = [("organisations", "0002_alter_organisation_phone")]

    operations = [
        migrations.AlterField("organisation", "county",
                              models.CharField(blank=True, choices=core.constants.COUNTY_CHOICES, max_length=40)),
        migrations.AlterField("organisation", "contact_person", models.CharField(blank=True, max_length=120)),
        migrations.AlterField("organisation", "email", models.EmailField(blank=True, max_length=254)),
        migrations.AlterField("organisation", "phone", core.phone.KenyanPhoneField(blank=True, max_length=13)),
    ]
