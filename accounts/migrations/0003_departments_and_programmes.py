"""
Adds Department and Programme, and turns StudentProfile.programme from free
text into a link to a Programme.

Existing data is kept: every distinct programme name already typed in is
turned into a Programme (under a "General" department that the
administrator can rename later), and each student is linked to it.
"""

import re

import django.db.models.deletion
from django.db import migrations, models


def text_to_programmes(apps, schema_editor):
    Department = apps.get_model("accounts", "Department")
    Programme = apps.get_model("accounts", "Programme")
    StudentProfile = apps.get_model("accounts", "StudentProfile")
    names = sorted({p.programme_text.strip() for p in StudentProfile.objects.all() if p.programme_text.strip()})
    if not names and not StudentProfile.objects.exists():
        return
    general, _ = Department.objects.get_or_create(code="GEN", defaults={"name": "General"})
    used_codes = set(Programme.objects.values_list("code", flat=True))
    by_name = {}
    for name in names or ["Unspecified programme"]:
        # "BSc Computer Science" -> "BSC-CS"
        words = re.findall(r"[A-Za-z0-9]+", name.upper())
        base = (words[0] + ("-" + "".join(w[0] for w in words[1:]) if len(words) > 1 else "") if words else "PROG")[:16]
        code, n = base, 2
        while code in used_codes:
            code, n = f"{base}-{n}", n + 1
        used_codes.add(code)
        by_name[name] = Programme.objects.create(department=general, name=name, code=code)
    fallback = next(iter(by_name.values()))
    for profile in StudentProfile.objects.all():
        profile.programme_link = by_name.get(profile.programme_text.strip(), fallback)
        profile.save(update_fields=["programme_link"])


def programmes_to_text(apps, schema_editor):
    StudentProfile = apps.get_model("accounts", "StudentProfile")
    for profile in StudentProfile.objects.select_related("programme_link"):
        profile.programme_text = profile.programme_link.name if profile.programme_link_id else ""
        profile.save(update_fields=["programme_text"])


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0002_alter_industrysupervisorprofile_phone_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="Department",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=150, unique=True)),
                ("code", models.CharField(help_text="Short code, e.g. COMP.", max_length=20, unique=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="Programme",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(help_text="E.g. BSc Computer Science.", max_length=150, unique=True)),
                ("code", models.CharField(help_text="Short code, e.g. BSC-CS.", max_length=20, unique=True)),
                ("is_active", models.BooleanField(default=True)),
                ("department", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                                 related_name="programmes", to="accounts.department")),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.RenameField("studentprofile", "programme", "programme_text"),
        # A default lets this migration also be reversed cleanly.
        migrations.AlterField("studentprofile", "programme_text", models.CharField(default="", max_length=150)),
        migrations.AddField(
            model_name="studentprofile",
            name="programme_link",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="+", to="accounts.programme"),
        ),
        migrations.RunPython(text_to_programmes, programmes_to_text),
        migrations.RemoveField("studentprofile", "programme_text"),
        migrations.RenameField("studentprofile", "programme_link", "programme"),
        migrations.AlterField(
            model_name="studentprofile",
            name="programme",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,
                                    related_name="students", to="accounts.programme"),
        ),
    ]
