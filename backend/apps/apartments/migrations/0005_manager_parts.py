from django.db import migrations, models
from django.db.backends.base.schema import BaseDatabaseSchemaEditor
from django.db.migrations.state import StateApps

EVERYTHING = ["BILLING", "EXPENSES", "CLEANING", "MAINTENANCE", "WASTE"]


def managers_keep_everything(apps: StateApps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    """A manager of before edited every part."""
    tenancy = apps.get_model("apartments", "Tenancy")
    tenancy.objects.filter(is_manager=True).update(manages=EVERYTHING)


def only_full_managers_stay(apps: StateApps, schema_editor: BaseDatabaseSchemaEditor) -> None:
    """Back: a manager of some parts must not get the others, so he becomes a resident."""
    tenancy = apps.get_model("apartments", "Tenancy")
    full = [t.pk for t in tenancy.objects.all() if set(t.manages) >= set(EVERYTHING)]
    tenancy.objects.filter(pk__in=full).update(is_manager=True)


class Migration(migrations.Migration):
    """The manager role becomes a list of the parts of the app the person edits."""

    dependencies = [
        ("apartments", "0004_kind_modules_managers"),
    ]

    operations = [
        migrations.AddField(
            model_name="tenancy",
            name="manages",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(managers_keep_everything, only_full_managers_stay),
        migrations.RemoveField(
            model_name="tenancy",
            name="is_manager",
        ),
    ]
