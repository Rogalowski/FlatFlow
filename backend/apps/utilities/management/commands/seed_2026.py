"""``manage.py seed_2026 [--owner-email <email>] [--file <xlsx>]``: the apartment "Na Krzywka"
with January-November 2026.

Idempotent per section: utilities (stage 2), purchases, cleaning and maintenance (stage 3) are
each added only when the apartment has none of them yet, every run in one transaction. People,
rooms, tariffs, maintenance, January-November meter readings, purchases and cleaning weeks live in
Python (extracted from the 2026 sheet without personal e-mails); ``--file`` remains as an optional
spreadsheet override. Each sheet month (read on the 2nd of the next month) becomes a calendar-month
period (design M1).
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import openpyxl
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.apartments.services import save_tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.maintenance.models import MaintenanceItem
from apps.utilities.models import (
    Meter,
    SharePayment,
    TariffComponent,
    TariffVersion,
    UtilityService,
)
from apps.utilities.schemas import EntryIn, PaymentIn, PeriodIn, ReadingIn
from apps.utilities.services import billing
from apps.utilities.services.catalog import save_tariff

APARTMENT = "Na Krzywka"
YEAR = 2026
ROOMS = [("Pokój 1", "0.4418"), ("Pokój 2", "0.2971"), ("Pokój 3", "0.2611")]
# name, room index, start, end (None = still living there); the owner first
PEOPLE: list[tuple[str, int, date, date | None]] = [
    ("Jacek", 0, date(2026, 1, 1), None),
    ("Kamil", 1, date(2026, 1, 1), date(2026, 9, 30)),
    ("Przemek", 1, date(2026, 10, 1), None),
    ("Mikołaj", 2, date(2026, 1, 1), date(2026, 10, 31)),
    ("Remik", 2, date(2026, 11, 1), None),
]
Code = UtilityService.Code
Kind = TariffComponent.Kind
# code, name, unit, opt-out, meters
UTILITIES: list[tuple[str, str, str, bool, list[str]]] = [
    (Code.GAS, "Gaz", "m3", False, ["Gazomierz"]),
    (Code.ELECTRICITY, "Prąd", "kWh", False, ["Licznik prądu"]),
    (Code.WATER, "Woda i ścieki", "m3", False, ["Wodomierz 1", "Wodomierz 2"]),
    (Code.TRASH, "Śmieci", "", False, []),
    (Code.INTERNET, "Internet 0,6 Gb/s", "", True, []),
]
ELECTRICITY: list[tuple[str, str, str]] = [
    (Kind.VARIABLE_UNIT, "Energia czynna", "0.505"),
    (Kind.VARIABLE_UNIT, "Dystrybucja zmienna", "0.2486"),
    (Kind.VARIABLE_UNIT, "Opłata kogeneracyjna", "0.00618"),
    (Kind.VARIABLE_UNIT, "Opłata jakościowa", "0.0314"),
    (Kind.FIXED_MONTHLY_PRORATED, "Opłata handlowa", "7.25"),
    (Kind.FIXED_MONTHLY_PRORATED, "Dystrybucja stała", "13.98"),
    (Kind.FIXED_MONTHLY_PRORATED, "Opłata przejściowa", "0.02"),
    (Kind.FIXED_MONTHLY_PRORATED, "Opłata mocowa", "2.66"),
    (Kind.FIXED_MONTHLY_PRORATED, "Opłata abonamentowa", "3.84"),
]
# code, name, valid from, valid to, VAT, conversion, split, components (spec section 5)
TARIFFS: list[tuple[str, str, date, date | None, str, str, str, list[tuple[str, str, str]]]] = [
    (
        Code.GAS,
        "Gaz W-2.12T",
        date(2026, 1, 1),
        None,
        "0.23",
        "11.533",
        "BY_ROOM_WEIGHT",
        [
            (Kind.VARIABLE_UNIT, "Paliwo gazowe", "0.239"),
            (Kind.VARIABLE_UNIT, "Dystrybucja zmienna", "0.05682"),
            (Kind.FIXED_MONTHLY_PRORATED, "Opłata abonamentowa", "15.49"),
            (Kind.FIXED_MONTHLY_PRORATED, "Dystrybucja stała", "8.81"),
        ],
    ),
    (
        Code.ELECTRICITY,
        "Prąd G11 v1",
        date(2026, 1, 1),
        date(2026, 4, 30),
        "0.23",
        "1",
        "EQUAL",
        ELECTRICITY,
    ),
    (
        Code.ELECTRICITY,
        "Prąd G11 v2",
        date(2026, 5, 1),
        None,
        "0.23",
        "1",
        "BY_ROOM_WEIGHT",
        ELECTRICITY,
    ),
    (
        Code.WATER,
        "Woda i ścieki v1",
        date(2026, 1, 1),
        date(2026, 8, 31),
        "0",
        "1",
        "EQUAL",
        [(Kind.VARIABLE_UNIT, "Woda i ścieki", "15.62")],
    ),
    (
        Code.WATER,
        "Woda i ścieki v2",
        date(2026, 9, 1),
        None,
        "0",
        "1",
        "EQUAL",
        [(Kind.VARIABLE_UNIT, "Woda i ścieki", "15.69")],
    ),
    (
        Code.TRASH,
        "Śmieci",
        date(2026, 1, 1),
        None,
        "0",
        "1",
        "EQUAL",
        [(Kind.PER_PERSON, "Odbiór odpadów", "10.80")],
    ),
    (
        Code.INTERNET,
        "Internet 0,6 Gb/s",
        date(2026, 1, 1),
        None,
        "0",
        "1",
        "EQUAL",
        [(Kind.FIXED_MONTHLY_PRORATED, "Abonament", "60.00")],
    ),
]
METERED = {"Gaz": Code.GAS, "Prąd": Code.ELECTRICITY, "Woda": Code.WATER}
COL_LABEL, COL_FROM, COL_BEFORE, COL_TO, COL_AFTER = 8, 9, 10, 11, 12  # I, J, K, L, M
COL_BOUGHT, COL_WHO, COL_AMOUNT, COL_WHAT = 1, 2, 3, 4  # B, C, D, E
NOBODY = "NIKT"
LAST_WEEK = 48  # spec: weeks 1-48 of 2026
DUTIES = [  # name, color, default (the whole-week duty of the sheet)
    ("Całe mieszkanie", "#1B4332", True),
    ("Kuchnia", "#2D6A4F", False),
    ("Łazienka", "#5C6B64", False),
    ("Korytarz", "#D97706", False),
    ("Śmieci", "#111815", False),
]
# name, last done, interval in days, vendor (spec section 9)
MAINTENANCE: list[tuple[str, date, int | None, str]] = [
    ("Zapach AirWick (korytarz)", date(2026, 9, 3), None, ""),
    ("Filtr wody AQUAPHOR A5 MG", date(2026, 7, 7), 90, ""),
    ("Piec gazowy Termet Termex Eco", date(2026, 1, 5), 365, "Piotr Gajos, tel. 506121510"),
    ("Czujniki czadu i gazu", date(2025, 12, 17), None, ""),
]

# Built-in 2026 dataset (months 1-11, purchases, cleaning weeks) without personal e-mails:
# (month, reading_date, note, gas_before/after, electricity_before/after, water_meters_before/after)
_BUILTIN_MONTHS: list[
    tuple[
        int,
        date,
        str,
        tuple[str, str],
        tuple[str, str],
        list[tuple[str, str]],
    ]
] = [
    (
        1,
        date(2026, 2, 2),
        "",
        ("2920.000", "3096.000"),
        ("6260.000", "6408.000"),
        [("461", "464"), ("268.5", "271.3")],
    ),
    (
        2,
        date(2026, 3, 2),
        "",
        ("3096.000", "3233.000"),
        ("6408.000", "6543.900"),
        [("464", "466.7"), ("271.3", "273.6")],
    ),
    (
        3,
        date(2026, 3, 27),
        "liczniki spisane 27.03.2026",
        ("3233.000", "3268.000"),
        ("6543.900", "6645.000"),
        [("466.7", "468.5"), ("273.6", "275.4")],
    ),
    (
        4,
        date(2026, 5, 2),
        "liczniki od wprowadzki Kamila 10.04.2026",
        ("3289.900", "3300.800"),
        ("6713.500", "6810.700"),
        [("469.4", "471.7"), ("276.4", "278.5")],
    ),
    (
        5,
        date(2026, 6, 2),
        "",
        ("3300.800", "3313.100"),
        ("6810.700", "6947.900"),
        [("471.7", "475"), ("278.5", "281.9")],
    ),
    (
        6,
        date(2026, 7, 2),
        "",
        ("3313.100", "3323.900"),
        ("6947.900", "7090.000"),
        [("475", "478.2"), ("281.9", "285.45")],
    ),
    (
        7,
        date(2026, 8, 2),
        "",
        ("3323.900", "3336.500"),
        ("7090.000", "7220.600"),
        [("478.2", "481.8"), ("285.45", "289.6")],
    ),
    (
        8,
        date(2026, 9, 2),
        "",
        ("3336.500", "3343.600"),
        ("7220.600", "7357.600"),
        [("481.8", "484.6"), ("289.6", "294.1")],
    ),
    (
        9,
        date(2026, 10, 2),
        "",
        ("3343.600", "3353.700"),
        ("7357.600", "7482.400"),
        [("484.6", "487.6"), ("294.1", "297.3")],
    ),
    (
        10,
        date(2026, 11, 2),
        "",
        ("3353.700", "3406.100"),
        ("7482.400", "7644.000"),
        [("487.6", "492"), ("297.3", "301")],
    ),
    (
        11,
        date(2026, 12, 2),
        "",
        ("3406.100", "3518.900"),
        ("7644.000", "7809.000"),
        [("492", "496.4"), ("301", "304.9")],
    ),
]
_BUILTIN_PURCHASES: list[tuple[date, str, str, str]] = [
    (date(2026, 1, 7), "Jacek", "31.00", "Reczniki papierowe x6"),
    (date(2026, 1, 22), "Jacek", "16.00", "2x pronto do podlóg"),
    (date(2026, 2, 2), "Jacek", "9.00", "Odświeżacz powietrza"),
    (date(2026, 3, 9), "Jacek", "50.00", "6x8szt"),
]
_BUILTIN_WEEKS: list[tuple[date, str]] = [
    (date(2025, 12, 29), "NIKT"),
    (date(2026, 1, 5), "Jacek"),
    (date(2026, 1, 12), "Krzysiek"),
    (date(2026, 1, 19), "Krzysiek"),
    (date(2026, 1, 26), "Mikołaj"),
    (date(2026, 2, 2), "Mikołaj"),
    (date(2026, 2, 9), "Jacek"),
    (date(2026, 2, 16), "Jacek"),
    (date(2026, 2, 23), "Krzysiek"),
    (date(2026, 3, 2), "Krzysiek"),
    (date(2026, 3, 9), "Mikołaj"),
    (date(2026, 3, 16), "Mikołaj"),
    (date(2026, 3, 23), "Jacek"),
    (date(2026, 3, 30), "Jacek"),
    (date(2026, 4, 6), "Mikołaj"),
    (date(2026, 4, 13), "Mikołaj"),
    (date(2026, 4, 20), "Jacek"),
    (date(2026, 4, 27), "Jacek"),
    (date(2026, 5, 4), "Mikołaj"),
    (date(2026, 5, 11), "Mikołaj"),
    (date(2026, 5, 18), "Kamil"),
    (date(2026, 5, 25), "Kamil"),
    (date(2026, 6, 1), "Jacek"),
    (date(2026, 6, 8), "Jacek"),
    (date(2026, 6, 15), "Mikołaj"),
    (date(2026, 6, 22), "Mikołaj"),
    (date(2026, 6, 29), "Kamil"),
    (date(2026, 7, 6), "Kamil"),
    (date(2026, 7, 13), "Mikołaj"),
    (date(2026, 7, 20), "Mikołaj"),
    (date(2026, 7, 27), "Kamil"),
    (date(2026, 8, 3), "Kamil"),
    (date(2026, 8, 10), "Janek"),
    (date(2026, 8, 17), "Jacek"),
    (date(2026, 8, 24), "Janek"),
    (date(2026, 8, 31), "Jacek"),
    (date(2026, 9, 7), "Jacek"),
    (date(2026, 9, 14), "Kamil"),
    (date(2026, 9, 21), "Kamil"),
    (date(2026, 9, 28), "Jacek"),
    (date(2026, 10, 5), "Jacek"),
    (date(2026, 10, 12), "Kamil"),
    (date(2026, 10, 19), "NIKT"),
    (date(2026, 10, 26), "Kamil"),
    (date(2026, 11, 2), "Jacek"),
    (date(2026, 11, 9), "Jacek"),
    (date(2026, 11, 16), "Kamil"),
    (date(2026, 11, 23), "Kamil"),
]


@dataclass
class Sheet:
    owner_email: str
    months: list[Month]
    purchases: list[tuple[date, str, Decimal, str]]  # day, who, amount, what
    weeks: list[tuple[date, str]]  # Monday, who (or NIKT)


@dataclass
class Month:
    """One month of the sheet: readings per utility code, as (before, after) per meter."""

    month: int
    reading_date: date
    note: str
    readings: dict[str, list[tuple[Decimal, Decimal]]] = field(default_factory=dict)


FORMULA = re.compile(r"=?\d+(?:\.\d+)?(?:\+\d+(?:\.\d+)?)*")


def _numbers(value: Any, row: int) -> list[Decimal]:
    """A cell as meter states: a number, or the addends of a formula such as ``=461+268.5``."""
    if isinstance(value, str):
        if not FORMULA.fullmatch(value.replace(" ", "")):
            raise CommandError(f"Row {row}: expected a number or a sum of numbers, got {value!r}")
        return [Decimal(n) for n in re.findall(r"\d+(?:\.\d+)?", value)]
    if not isinstance(value, (int, float)):
        raise CommandError(f"Row {row}: expected a meter reading, got {value!r}")
    # openpyxl gives numbers as float; str() is their shortest form, the text of the file
    return [Decimal(str(value)).quantize(Decimal("0.001"))]


def _date(value: Any, row: int) -> date:
    if not isinstance(value, datetime):
        raise CommandError(f"Row {row}: expected a date, got {value!r}")
    return value.date()


def read_sheet(path: Path) -> Sheet:
    """Owner e-mail (cell B4), months January-November with readings, purchases, weeks."""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False)
    if str(YEAR) not in workbook.sheetnames:
        raise CommandError(f"No sheet {YEAR} in {path.name}")
    rows = [tuple(r) for r in workbook[str(YEAR)].iter_rows(max_col=17, values_only=True)]
    workbook.close()
    months: dict[int, Month] = {}
    for i, row in enumerate(rows):
        label = row[COL_LABEL] if len(row) > COL_AFTER else None
        if not (isinstance(label, str) and label.startswith("Gaz")) or row[COL_AFTER] is None:
            continue
        header = str(rows[i - 2][COL_LABEL] or "")
        note = m.group(1) if (m := re.search(r"\((.+)\)", header)) else ""
        read = re.search(r"spisane (\d{2})\.(\d{2})\.(\d{4})", header)
        to = _date(row[COL_TO], i + 1)
        reading_date = date(int(read[3]), int(read[2]), int(read[1])) if read else to
        month = Month(_date(row[COL_FROM], i + 1).month, reading_date, note)
        if month.month == 12:
            continue  # spec: the owner enters December by hand
        if month.month in months:
            raise CommandError(f"Row {i + 1}: month {month.month} appears twice")
        for offset, (prefix, code) in enumerate(METERED.items()):
            cells = rows[i + offset]
            if not str(cells[COL_LABEL]).startswith(prefix):
                raise CommandError(f"Row {i + offset + 1}: expected the {prefix} row")
            before = _numbers(cells[COL_BEFORE], i + offset + 1)
            after = _numbers(cells[COL_AFTER], i + offset + 1)
            if len(before) != len(after):
                raise CommandError(f"Row {i + offset + 1}: meters before/after do not match")
            month.readings[code] = list(zip(before, after, strict=True))
        months[month.month] = month
    return Sheet(
        owner_email=str(rows[3][1] or "").strip(),
        months=[months[m] for m in sorted(months)],
        purchases=_purchases(rows),
        weeks=_weeks(rows),
    )


def _purchases(rows: list[tuple[Any, ...]]) -> list[tuple[date, str, Decimal, str]]:
    """The shopping list rows: when (B), who (C), how much (D), what (E)."""
    found = []
    for row in rows:
        when, who, amount = row[COL_BOUGHT], row[COL_WHO], row[COL_AMOUNT]
        if isinstance(when, datetime) and isinstance(who, str) and isinstance(amount, (int, float)):
            amount_dec = Decimal(str(amount)).quantize(Decimal("0.01"))
            found.append((when.date(), who.strip(), amount_dec, str(row[COL_WHAT] or "").strip()))
    return found


def _weeks(rows: list[tuple[Any, ...]]) -> list[tuple[date, str]]:
    """Cleaning weeks: who (I) and the days Tuesday-Sunday (K-P) as dates; the first entry of a
    week wins (month blocks repeat the boundary weeks); only 2026-W01..W48."""
    weeks: dict[date, str] = {}
    for row in rows:
        who, days = row[COL_LABEL], row[COL_BEFORE : COL_BEFORE + 6]
        if not isinstance(who, str) or not all(isinstance(d, datetime) for d in days):
            continue
        monday = days[0].date() - timedelta(days=1)
        iso = monday.isocalendar()
        if iso.year == YEAR and iso.week <= LAST_WEEK:
            weeks.setdefault(monday, who.replace("\xad", "").strip())
    return sorted(weeks.items())


def builtin_sheet() -> Sheet:
    """Built-in January-November 2026 data (same numbers as the spreadsheet, without e-mails)."""

    def pairs(items: list[tuple[str, str]]) -> list[tuple[Decimal, Decimal]]:
        return [(Decimal(b), Decimal(a)) for b, a in items]

    months = [
        Month(
            month=month,
            reading_date=reading_date,
            note=note,
            readings={
                Code.GAS: pairs([gas]),
                Code.ELECTRICITY: pairs([electricity]),
                Code.WATER: pairs(water),
            },
        )
        for month, reading_date, note, gas, electricity, water in _BUILTIN_MONTHS
    ]
    purchases = [(day, who, Decimal(amount), what) for day, who, amount, what in _BUILTIN_PURCHASES]
    return Sheet(owner_email="", months=months, purchases=purchases, weeks=list(_BUILTIN_WEEKS))


def _resolve_owner_email(sheet_email: str, option: str | None) -> str:
    if option:
        email = option.strip().lower()
    elif sheet_email:
        email = sheet_email.strip().lower()
    else:
        superusers = list(
            User.objects.filter(is_superuser=True)
            .order_by("pk")
            .values_list("email", flat=True)[:2]
        )
        if len(superusers) != 1:
            raise CommandError("Pass --owner-email <email>")
        email = superusers[0]
    if "@" not in email:
        raise CommandError("Invalid or missing owner e-mail: pass --owner-email")
    return email


class Command(BaseCommand):
    help = "Seed the apartment 'Na Krzywka' with January-November 2026."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--file",
            type=Path,
            help="optional .xlsx override (defaults to the built-in 2026 dataset)",
        )
        parser.add_argument(
            "--owner-email",
            help="owner e-mail (defaults to cell B4 with --file, or the sole superuser)",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        path: Path | None = options["file"]
        if path is not None:
            if not path.is_file():
                raise CommandError(f"No such file: {path}")
            sheet = read_sheet(path)
        else:
            sheet = builtin_sheet()
        email = _resolve_owner_email(sheet.owner_email, options["owner_email"])
        owner = User.objects.filter(email=email).first()
        apartment = Apartment.objects.filter(owner=owner, name=APARTMENT).first() if owner else None
        added = []
        with transaction.atomic():
            if apartment is None:
                owner = owner or User.objects.create_user(email, display_name=PEOPLE[0][0])
                apartment = self._seed(owner, sheet.months)
                added.append(f"{len(sheet.months)} periods")
            if not apartment.shared_expenses.exists():
                added.append(f"{self._purchases(apartment, sheet)} purchases")
            if not apartment.cleaning_duties.exists():
                added.append(f"{self._cleaning(apartment, sheet)} cleaning weeks")
            if not apartment.maintenance_items.exists():
                added.append(f"{self._maintenance(apartment)} maintenance items")
        if not added:
            self.stdout.write(f"{APARTMENT} of {email} is already seeded - nothing to do")
            return
        self.stdout.write(f"Seeded {APARTMENT} (id {apartment.pk}) for {email}: {', '.join(added)}")

    def _person(self, apartment: Apartment, name: str) -> User:
        return apartment.owner if name == PEOPLE[0][0] else self._tenant(name)

    def _purchases(self, apartment: Apartment, sheet: Sheet) -> int:
        for day, who, amount, what in sheet.purchases:
            person = self._person(apartment, who)
            SharedExpense.objects.create(
                apartment=apartment,
                paid_by=person,
                expense_date=day,
                billing_year=day.year,
                amount=amount,
                description=what,
                created_by=person,
            )
        return len(sheet.purchases)

    def _cleaning(self, apartment: Apartment, sheet: Sheet) -> int:
        """Duties, then the sheet's weeks: the whole apartment for the person of the week,
        'NIKT' = nobody. People of the schedule without a stay (Krzysiek, Janek) are kept as
        historical participants."""
        duties = [
            CleaningDutyType.objects.create(
                apartment=apartment, name=name, color_hex=color, is_default=default, sort_order=i
            )
            for i, (name, color, default) in enumerate(DUTIES)
        ]
        for monday, who in sheet.weeks:
            iso = monday.isocalendar()
            start = monday + timedelta(days=apartment.week_shift)
            slot = CleaningScheduleSlot.objects.create(
                apartment=apartment,
                week_start=start,
                week_end=start + timedelta(days=6),
                iso_year=iso.year,
                iso_week=iso.week,
                is_skipped=who == NOBODY,
            )
            if who != NOBODY:
                assignment = CleaningTaskAssignment.objects.create(
                    schedule_slot=slot, duty_type=duties[0]
                )
                assignment.assigned_users.add(self._person(apartment, who))
        return len(sheet.weeks)

    def _maintenance(self, apartment: Apartment) -> int:
        for name, done, interval, vendor in MAINTENANCE:
            MaintenanceItem.objects.create(
                apartment=apartment,
                name=name,
                last_done_date=done,
                interval_days=interval,
                vendor_info=vendor,
            )
        return len(MAINTENANCE)

    def _seed(self, owner: User, months: list[Month]) -> Apartment:
        today = timezone.localdate()
        apartment = Apartment.objects.create(
            owner=owner, name=APARTMENT, theme_preset=Apartment.Theme.MODERN_TOWER
        )
        rooms = [
            Room.objects.create(
                apartment=apartment, name=name, cost_weight=Decimal(weight), sort_order=i
            )
            for i, (name, weight) in enumerate(ROOMS, start=1)
        ]
        for name, room, start, end in PEOPLE:
            user = owner if name == PEOPLE[0][0] else self._tenant(name)
            role = Tenancy.Role.OWNER_RESIDENT if user == owner else Tenancy.Role.TENANT
            status = Tenancy.Status.ARCHIVED if end else Tenancy.Status.ACTIVE
            save_tenancy(
                Tenancy(
                    apartment=apartment,
                    room=rooms[room],
                    user=user,
                    role=role,
                    start_date=start,
                    end_date=end,
                    status=status,
                ),
                today,
            )
        services: dict[str, UtilityService] = {}
        meters: dict[str, list[Meter]] = {}
        for i, (code, name, unit, opt_out, meter_names) in enumerate(UTILITIES):
            services[code] = UtilityService.objects.create(
                apartment=apartment,
                code=code,
                name=name,
                unit=unit,
                is_metered=bool(meter_names),
                allow_opt_out=opt_out,
                sort_order=i,
            )
            meters[code] = [
                Meter.objects.create(utility_service=services[code], name=m) for m in meter_names
            ]
        for code, name, start, end, vat, conversion, split, components in TARIFFS:
            tariff = TariffVersion(
                utility_service=services[code],
                name=name,
                valid_from=start,
                valid_to=end,
                vat_rate=Decimal(vat),
                conversion_factor=Decimal(conversion),
                split_method=split,
            )
            save_tariff(
                tariff,
                components=[
                    TariffComponent(
                        name=n, component_type=k, unit_price_net=Decimal(p), sort_order=j
                    )
                    for j, (k, n, p) in enumerate(components)
                ],
            )
        for month in months:
            self._period(apartment, owner, month, services, meters)
        return apartment

    def _tenant(self, name: str) -> User:
        slug = name.lower().replace("ł", "l")
        email = f"{slug}@flatflow.invalid"
        return User.objects.filter(email=email).first() or User.objects.create_user(
            email, display_name=name
        )

    def _period(
        self,
        apartment: Apartment,
        owner: User,
        month: Month,
        services: dict[str, UtilityService],
        meters: dict[str, list[Meter]],
    ) -> None:
        period = billing.create_period(
            apartment,
            PeriodIn(
                year=YEAR, month=month.month, reading_date=month.reading_date, notes=month.note
            ),
        )
        for code, service in services.items():
            readings = [
                ReadingIn(meter_id=meter.pk, value_before=before, value_after=after)
                for meter, (before, after) in zip(
                    meters[code], month.readings.get(code, []), strict=True
                )
            ]
            billing.add_entry(period, EntryIn(utility_service_id=service.pk, readings=readings))
        published = timezone.make_aware(datetime.combine(month.reading_date, time(12)))
        billing.publish(period, now=published, notify_tenants=False)
        for share in period.shares.all():
            billing.add_payment(
                share,
                PaymentIn(
                    amount=share.grand_total,
                    paid_at=month.reading_date,
                    payment_method=SharePayment.Method.TRANSFER,
                    note="seed 2026",
                ),
                owner,
                notify_tenant=False,
            )
