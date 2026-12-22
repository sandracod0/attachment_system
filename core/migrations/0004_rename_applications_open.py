from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("core", "0003_letter_settings")]

    operations = [
        migrations.RenameField("systemsettings", "applications_open", "submissions_open"),
    ]
