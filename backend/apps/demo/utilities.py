"""The utilities of the fictional apartments (``seed_demo``, ``seed_dev`` and the public demo)."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from apps.apartments.models import Apartment
from apps.utilities.models import Meter, TariffComponent, TariffVersion
from apps.utilities.models import UtilityService as Service
from apps.utilities.services.catalog import save_tariff

Kind = TariffComponent.Kind
# code, name, unit, metered, opt-out, split, VAT, conversion, components
UTILITIES: list[tuple[str, str, str, bool, bool, str, str, str, list[tuple[str, str, str]]]] = [
    (
        Service.Code.GAS,
        "Gaz",
        "m3",
        True,
        False,
        "BY_ROOM_WEIGHT",
        "0.23",
        "11.533",
        [
            (Kind.VARIABLE_UNIT, "Paliwo gazowe", "0.239"),
            (Kind.VARIABLE_UNIT, "Dystrybucja zmienna", "0.05682"),
            (Kind.FIXED_MONTHLY_PRORATED, "Opłata abonamentowa", "15.49"),
        ],
    ),
    (
        Service.Code.ELECTRICITY,
        "Prąd",
        "kWh",
        True,
        False,
        "BY_ROOM_WEIGHT",
        "0.23",
        "1",
        [
            (Kind.VARIABLE_UNIT, "Energia czynna", "0.505"),
            (Kind.VARIABLE_UNIT, "Dystrybucja zmienna", "0.2486"),
            (Kind.FIXED_MONTHLY_PRORATED, "Opłaty stałe", "27.75"),
        ],
    ),
    (
        Service.Code.TRASH,
        "Śmieci",
        "",
        False,
        False,
        "EQUAL",
        "0",
        "1",
        [(Kind.PER_PERSON, "Odbiór odpadów", "10.80")],
    ),
    (
        Service.Code.INTERNET,
        "Internet",
        "",
        False,
        True,
        "EQUAL",
        "0",
        "1",
        [(Kind.FIXED_MONTHLY_PRORATED, "Abonament", "60.00")],
    ),
]
EN = {
    "Gaz": "Gas",
    "Prąd": "Electricity",
    "Śmieci": "Waste collection",
    "Internet": "Internet",
    "Licznik: Gaz": "Meter: Gas",
    "Licznik: Prąd": "Meter: Electricity",
    "Paliwo gazowe": "Gas fuel",
    "Dystrybucja zmienna": "Variable distribution",
    "Opłata abonamentowa": "Subscription fee",
    "Energia czynna": "Active energy",
    "Opłaty stałe": "Fixed charges",
    "Odbiór odpadów": "Waste collection",
    "Abonament": "Subscription",
}


def months_before(today: date, count: int) -> list[tuple[int, int]]:
    """The ``count`` calendar months before the current one, oldest first."""
    found: list[tuple[int, int]] = []
    year, month = today.year, today.month
    for _ in range(count):
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
        found.insert(0, (year, month))
    return found


def add_utilities(
    apartment: Apartment, start: date, say: Callable[[str], str] = str
) -> tuple[dict[str, Service], dict[str, Meter]]:
    """``UTILITIES`` with their tariffs from ``start``, by code; ``say`` translates the names."""
    services: dict[str, Service] = {}
    meters: dict[str, Meter] = {}
    for i, (code, name, unit, metered, opt_out, split, vat, factor, parts) in enumerate(UTILITIES):
        service = Service.objects.create(
            apartment=apartment,
            code=code,
            name=say(name),
            unit=unit,
            is_metered=metered,
            allow_opt_out=opt_out,
            sort_order=i,
        )
        services[code] = service
        if metered:
            meters[code] = Meter.objects.create(
                utility_service=service, name=say(f"Licznik: {name}")
            )
        save_tariff(
            TariffVersion(
                utility_service=service,
                name=say(name),
                valid_from=start,
                vat_rate=Decimal(vat),
                conversion_factor=Decimal(factor),
                split_method=split,
            ),
            components=[
                TariffComponent(
                    name=say(label),
                    component_type=kind,
                    unit_price_net=Decimal(price),
                    sort_order=j,
                )
                for j, (kind, label, price) in enumerate(parts)
            ],
        )
    return services, meters
