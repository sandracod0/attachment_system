from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("placements", "0001_initial"),
        ("applications", "0002_placement_submissions"),
    ]

    operations = [
        migrations.RenameField("placement", "application", "submission"),
    ]
