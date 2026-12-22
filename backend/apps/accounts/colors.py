"""Curated 20-color palette for residents and uniqueness helpers per apartment."""

from collections import Counter
from collections.abc import Iterable, Mapping
from typing import TYPE_CHECKING

from django.db.models import Q

if TYPE_CHECKING:
    from apps.accounts.models import User
    from apps.apartments.models import Apartment

USER_COLOR_PALETTE: tuple[str, ...] = (
    "#1B4332",  # Forest green
    "#2563EB",  # Royal blue
    "#EA580C",  # Vivid orange
    "#9333EA",  # Vivid purple
    "#DC2626",  # Scarlet red
    "#0891B2",  # Cyan teal
    "#CA8A04",  # Mustard gold
    "#DB2777",  # Hot pink
    "#64748B",  # Slate gray
    "#16A34A",  # Fresh leaf green
    "#1E3A8A",  # Deep navy
    "#65A30D",  # Lime moss
    "#881337",  # Wine burgundy
    "#78350F",  # Espresso brown
    "#581C87",  # Deep plum
    "#0C4A6E",  # Deep ocean
    "#C026D3",  # Bright fuchsia
    "#0F766E",  # Pine teal
    "#B45309",  # Warm amber
    "#3F6212",  # Moss olive
)
USER_COLOR_SET: frozenset[str] = frozenset(USER_COLOR_PALETTE)
DEFAULT_USER_COLOR = USER_COLOR_PALETTE[0]


def pick_free_color(
    used: Iterable[str],
    global_counts: Mapping[str, int] | None = None,
) -> str:
    """Return the first palette color not in ``used`` (or least globally used if exhausted)."""
    used_set = {c.upper() for c in used if c}
    for color in USER_COLOR_PALETTE:
        if color not in used_set:
            return color
    counts = global_counts or {}
    return min(USER_COLOR_PALETTE, key=lambda color: counts.get(color, 0))


def global_color_counts() -> Counter[str]:
    from apps.accounts.models import User

    return Counter(
        c.upper()
        for c in User.objects.exclude(color_hex="").values_list("color_hex", flat=True)
        if c
    )


def apartment_user_colors(
    apartment_id: int, *, exclude_user_id: int | None = None
) -> dict[str, str]:
    """Map ``color_hex -> display_name`` for users tied to the apartment (owner + all stays)."""
    from apps.accounts.models import User

    qs = (
        User.objects.filter(
            Q(owned_apartments__pk=apartment_id) | Q(tenancies__apartment_id=apartment_id)
        )
        .exclude(color_hex="")
        .filter(removed_at__isnull=True)
    )
    if exclude_user_id is not None:
        qs = qs.exclude(pk=exclude_user_id)
    co_users = qs.distinct().order_by("id").values_list("color_hex", "display_name")
    taken: dict[str, str] = {}
    for color, name in co_users:
        taken.setdefault(color.upper(), name)
    return taken


def taken_colors_for(user: User) -> dict[str, str]:
    """Map ``color_hex -> display_name`` for other users in any apartment shared with ``user``."""
    from apps.accounts.models import User
    from apps.apartments.models import Apartment

    apt_ids = list(
        Apartment.objects.filter(Q(owner=user) | Q(tenancies__user=user))
        .distinct()
        .values_list("pk", flat=True)
    )
    if not apt_ids:
        return {}
    co_users = (
        User.objects.filter(
            Q(owned_apartments__pk__in=apt_ids) | Q(tenancies__apartment_id__in=apt_ids)
        )
        .exclude(pk=user.pk)
        .exclude(color_hex="")
        .filter(removed_at__isnull=True)  # a deleted account no longer holds its color
        .distinct()
        .order_by("id")
        .values_list("color_hex", "display_name")
    )
    taken: dict[str, str] = {}
    for color, name in co_users:
        taken.setdefault(color.upper(), name)
    return taken


def ensure_apartment_user_color(user: User, apartment: Apartment) -> str:
    """Guarantee ``user`` has a unique color across shared apartments (keeps current if free)."""
    taken = taken_colors_for(user)
    if not taken:
        taken = apartment_user_colors(apartment.pk, exclude_user_id=user.pk)
    current = (user.color_hex or "").upper()
    if current in USER_COLOR_SET and current not in taken:
        if user.color_hex != current:
            user.color_hex = current
            user.save(update_fields=["color_hex"])
        return current
    chosen = pick_free_color(taken.keys(), global_color_counts())
    user.color_hex = chosen
    user.save(update_fields=["color_hex"])
    return chosen
