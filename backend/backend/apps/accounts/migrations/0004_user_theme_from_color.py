# Generated manually to match models and migrate legacy palette colors cleanly.

from collections import Counter
from typing import Any

from django.db import migrations, models
from django.db.models import Q

from apps.accounts.colors import USER_COLOR_SET, pick_free_color


def refresh_palette_colors(apps: Any, schema_editor: Any) -> None:
    """Remap users whose legacy color fell outside the refined 20-color palette."""
    User = apps.get_model("accounts", "User")
    Apartment = apps.get_model("apartments", "Apartment")

    counts: Counter[str] = Counter()
    assigned: dict[int, str] = {}
    for user in User.objects.order_by("id"):
        current = (user.color_hex or "").upper()
        apt_ids = list(
            Apartment.objects.filter(Q(owner_id=user.pk) | Q(tenancies__user_id=user.pk))
            .distinct()
            .values_list("pk", flat=True)
        )
        if apt_ids:
            co_ids = set(
                User.objects.filter(
                    Q(owned_apartments__pk__in=apt_ids) | Q(tenancies__apartment_id__in=apt_ids)
                )
                .exclude(pk=user.pk)
                .values_list("pk", flat=True)
            )
            used = {assigned[uid] for uid in co_ids if uid in assigned}
        else:
            used = set()
        if current in USER_COLOR_SET and current not in used:
            chosen = current
        else:
            chosen = pick_free_color(used | set(assigned.values()) if not apt_ids else used, counts)
        assigned[user.pk] = chosen
        counts[chosen] += 1
        if user.color_hex != chosen:
            User.objects.filter(pk=user.pk).update(color_hex=chosen)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_user_color_hex"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="theme_from_color",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(refresh_palette_colors, migrations.RunPython.noop),
    ]
