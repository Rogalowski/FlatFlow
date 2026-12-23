from typing import Any

from django.db import migrations, models

# The palette until 2026-12 and the same colors of the new one, in the order of USER_COLOR_PALETTE:
# one to one, so colors distinct within an apartment stay distinct
NEW_COLORS = {
    "#1B4332": "#29754C",
    "#2563EB": "#2D72C9",
    "#EA580C": "#D96F37",
    "#9333EA": "#8756BF",
    "#DC2626": "#CA4540",
    "#0891B2": "#389BB0",
    "#CA8A04": "#BA8B25",
    "#DB2777": "#D25589",
    "#64748B": "#7A7782",
    "#16A34A": "#3EA25B",
    "#1E3A8A": "#5D62B2",
    "#65A30D": "#8B9C33",
    "#881337": "#AC465E",
    "#78350F": "#8C5E46",
    "#581C87": "#8D538C",
    "#0C4A6E": "#2E7393",
    "#C026D3": "#B85EB6",
    "#0F766E": "#208780",
    "#B45309": "#AC6A1F",
    "#3F6212": "#727330",
}


def recolor(apps: Any, schema_editor: Any) -> None:
    User = apps.get_model("accounts", "User")
    for old, new in NEW_COLORS.items():
        User.objects.filter(color_hex=old).update(color_hex=new)


def restore(apps: Any, schema_editor: Any) -> None:
    User = apps.get_model("accounts", "User")
    for old, new in NEW_COLORS.items():
        User.objects.filter(color_hex=new).update(color_hex=old)


class Migration(migrations.Migration):
    dependencies = [("accounts", "0008_user_demo")]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="color_hex",
            field=models.CharField(default="#29754C", max_length=7),
        ),
        migrations.RunPython(recolor, restore),
    ]
