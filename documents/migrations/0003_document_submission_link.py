from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("documents", "0002_introduction_letters"),
        ("applications", "0002_placement_submissions"),
    ]

    operations = [
        migrations.RemoveConstraint(model_name="document", name="document_linked_to_exactly_one"),
        migrations.RenameField("document", "application", "submission"),
        migrations.AddConstraint(
            "document",
            models.CheckConstraint(
                condition=(models.Q(submission__isnull=False, placement__isnull=True)
                           | models.Q(submission__isnull=True, placement__isnull=False)),
                name="document_linked_to_exactly_one",
            ),
        ),
    ]
