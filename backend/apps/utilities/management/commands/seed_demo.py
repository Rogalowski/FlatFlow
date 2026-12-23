"""``manage.py seed_demo``: a fictional apartment for the screenshots of the public pages (B10 of
stage 9), never the real data of "Na Krzywka".

"Słoneczna 12" with Anna (owner, living there), Bartek and Celina: four utilities, the six months
before the current one published (before the 10th: before the previous one; the last one partly
unpaid and overdue), purchases of the year, a cleaning schedule of the coming weeks, maintenance
items, half a year of waste collections and a few change-log entries. Dates are relative to
today, so the dashboard looks lived-in whenever the screenshots are taken. Accounts use the
reserved ``.invalid`` domain (no mail ever leaves). Runs once: an existing demo apartment is left
as it is.
"""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.apartments.models import Apartment, Room, Tenancy
from apps.apartments.services import save_tenancy
from apps.audit.models import AuditEntry
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.maintenance.models import MaintenanceItem
from apps.utilities.models import Meter, SharePayment, TariffComponent, TariffVersion
from apps.utilities.models import UtilityService as Service
from apps.utilities.schemas import EntryIn, PaymentIn, PeriodIn, ReadingIn
from apps.utilities.services import billing
from apps.utilities.services.catalog import save_tariff
from apps.waste.models import WasteFraction, WastePickup

NAME = "Słoneczna 12"
ADDRESS = "ul. Słoneczna 12, Kraków"
# name, last name, e-mail, room index, rent
PEOPLE = [
    ("Anna", "Nowicka", "anna@demo.invalid", 0, None),
    ("Bartek", "Zieliński", "bartek@demo.invalid", 1, Decimal("1100.00")),
    ("Celina", "Wróbel", "celina@demo.invalid", 2, Decimal("950.00")),
]
ROOMS = [("Pokój duży", "0.4000"), ("Pokój średni", "0.3200"), ("Pokój mały", "0.2800")]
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
# Usage of the six months, oldest first: gas (m3) grows into the heating season
GAS = ["12.4", "10.1", "9.6", "17.8", "44.5", "79.2"]
ELECTRICITY = ["141.0", "152.5", "136.2", "128.9", "149.7", "171.3"]
PURCHASES = [  # months back, day, person, amount, what
    (5, 4, 0, "42.90", "Płyn do naczyń, gąbki"),
    (4, 11, 1, "35.00", "Papier toaletowy x16"),
    (3, 8, 2, "58.40", "Środki czystości"),
    (2, 19, 1, "27.50", "Worki na śmieci"),
    (1, 6, 0, "64.00", "Proszek do prania"),
    (1, 23, 2, "31.20", "Ręczniki papierowe"),
    (0, 3, 1, "48.70", "Kapsułki do zmywarki"),
]
DUTIES = [("Kuchnia", "#2D6A4F"), ("Łazienka", "#5C6B64"), ("Odkurzanie", "#D97706")]
MAINTENANCE = [  # name, days since done, interval
    ("Filtr wody", 84, 90),
    ("Przegląd pieca gazowego", 200, 365),
    ("Czujnik czadu: test", 30, 180),
]
WASTE = [  # kind, days to the first collection, weeks between them
    (WasteFraction.PLASTIC, 1, 2),
    (WasteFraction.PAPER, 1, 4),
    (WasteFraction.BIO, 8, 2),
    (WasteFraction.MIXED, 8, 2),
    (WasteFraction.GLASS, 15, 4),
]
# A bill is read on the 2nd of the next month and due 7 days later: overdue from the 10th
BILL_DAYS = 9


def months_before(today: date, count: int) -> list[tuple[int, int]]:
    """The ``count`` calendar months before the current one, oldest first."""
    found: list[tuple[int, int]] = []
    year, month = today.year, today.month
    for _ in range(count):
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
        found.insert(0, (year, month))
    return found


def add_utilities(apartment: Apartment, start: date) -> tuple[dict[str, Service], dict[str, Meter]]:
    """``UTILITIES`` with their tariffs from ``start``, by code (also for ``seed_dev``)."""
    services: dict[str, Service] = {}
    meters: dict[str, Meter] = {}
    for i, (code, name, unit, metered, opt_out, split, vat, factor, parts) in enumerate(UTILITIES):
        service = Service.objects.create(
            apartment=apartment,
            code=code,
            name=name,
            unit=unit,
            is_metered=metered,
            allow_opt_out=opt_out,
            sort_order=i,
        )
        services[code] = service
        if metered:
            meters[code] = Meter.objects.create(utility_service=service, name=f"Licznik: {name}")
        save_tariff(
            TariffVersion(
                utility_service=service,
                name=name,
                valid_from=start,
                vat_rate=Decimal(vat),
                conversion_factor=Decimal(factor),
                split_method=split,
            ),
            components=[
                TariffComponent(
                    name=label, component_type=kind, unit_price_net=Decimal(price), sort_order=j
                )
                for j, (kind, label, price) in enumerate(parts)
            ],
        )
    return services, meters


class Command(BaseCommand):
    help = "Seed the fictional apartment 'Słoneczna 12' for the public screenshots."

    def handle(self, *args: Any, **options: Any) -> None:
        if Apartment.objects.filter(name=NAME, owner__email=PEOPLE[0][2]).exists():
            self.stdout.write(f"{NAME} is already there - nothing to do")
            return
        today = timezone.localdate()
        with transaction.atomic():
            apartment = self._seed(today)
        self.stdout.write(f"Seeded {NAME} (id {apartment.pk}); log in as {PEOPLE[0][2]}")

    def _seed(self, today: date) -> Apartment:
        people = [
            User.objects.filter(email=email).first()
            or User.objects.create_user(
                email, display_name=name, last_name=last, phone=f"+4860010020{i}"
            )
            for i, (name, last, email, _room, _rent) in enumerate(PEOPLE)
        ]
        owner = people[0]
        apartment = Apartment.objects.create(
            owner=owner,
            name=NAME,
            address=ADDRESS,
            theme_preset=Apartment.Theme.FOREST_HOUSE,
            bank_account_iban="PL61109010140000071219812874",
            bank_recipient_name="Anna Nowicka",
        )
        rooms = [
            Room.objects.create(
                apartment=apartment, name=name, cost_weight=Decimal(weight), sort_order=i
            )
            for i, (name, weight) in enumerate(ROOMS, start=1)
        ]
        # Before the 10th the bill of the last month would not be overdue yet (or not even
        # published): the months then end one earlier
        months = months_before(today - timedelta(days=BILL_DAYS), len(GAS))
        start = date(*months[0], 1) - timedelta(days=90)
        for person, (_name, _last, _email, room, rent) in zip(people, PEOPLE, strict=True):
            save_tenancy(
                Tenancy(
                    apartment=apartment,
                    room=rooms[room],
                    user=person,
                    role=Tenancy.Role.OWNER_RESIDENT if person == owner else Tenancy.Role.TENANT,
                    start_date=start,
                    monthly_rent=rent,
                    status=Tenancy.Status.ACTIVE,
                ),
                today,
            )
        services, meters = add_utilities(apartment, start)
        readings: dict[str, Decimal] = {
            Service.Code.GAS: Decimal("4210.000"),
            Service.Code.ELECTRICITY: Decimal("9120.0"),
        }
        for index, (year, month) in enumerate(months):
            usage: dict[str, Decimal] = {
                Service.Code.GAS: Decimal(GAS[index]),
                Service.Code.ELECTRICITY: Decimal(ELECTRICITY[index]),
            }
            last = index == len(months) - 1
            self._period(apartment, owner, year, month, services, meters, readings, usage, last)
        self._purchases(apartment, people, today)
        self._cleaning(apartment, people, today)
        for name, days, interval in MAINTENANCE:
            MaintenanceItem.objects.create(
                apartment=apartment,
                name=name,
                last_done_date=today - timedelta(days=days),
                interval_days=interval,
            )
        WastePickup.objects.bulk_create(
            WastePickup(
                apartment=apartment, fraction=fraction, date=today + timedelta(days=first + ahead)
            )
            for fraction, first, weeks in WASTE
            for ahead in range(0, 180, weeks * 7)
        )
        return apartment

    def _period(
        self,
        apartment: Apartment,
        owner: User,
        year: int,
        month: int,
        services: dict[str, Service],
        meters: dict[str, Meter],
        readings: dict[str, Decimal],
        usage: dict[str, Decimal],
        last: bool,
    ) -> None:
        reading_date = date(year + month // 12, month % 12 + 1, 2)
        period = billing.create_period(
            apartment, PeriodIn(year=year, month=month, reading_date=reading_date)
        )
        for code, service in services.items():
            values = []
            if code in meters:
                before = readings[code]
                readings[code] = before + usage[code]
                values = [
                    ReadingIn(
                        meter_id=meters[code].pk, value_before=before, value_after=readings[code]
                    )
                ]
            billing.add_entry(period, EntryIn(utility_service_id=service.pk, readings=values))
        published = timezone.make_aware(datetime.combine(reading_date, time(12)))
        billing.publish(period, now=published, notify_tenants=False)
        for share in period.shares.select_related("tenancy__user"):
            person = share.tenancy.user
            if last and person != owner:  # the latest bill: Bartek paid a part, Celina nothing
                if person.display_name != PEOPLE[1][0]:
                    continue
                amount = Decimal("50.00")
            else:
                amount = share.grand_total
            billing.add_payment(
                share,
                PaymentIn(
                    amount=amount,
                    paid_at=reading_date + timedelta(days=3),
                    payment_method=SharePayment.Method.TRANSFER,
                    note="demo",
                ),
                owner,
                notify_tenant=False,
            )

    def _purchases(self, apartment: Apartment, people: list[User], today: date) -> None:
        for back, day, who, amount, what in PURCHASES:
            year, month = (months_before(today, back) or [(today.year, today.month)])[0]
            bought = date(year, month, min(day, 28))
            if bought > today:
                bought = today
            expense = SharedExpense.objects.create(
                apartment=apartment,
                paid_by=people[who],
                created_by=people[who],
                expense_date=bought,
                billing_year=bought.year,
                amount=Decimal(amount),
                description=what,
            )
            if back <= 1:  # the newest ones in the change log
                AuditEntry.objects.create(
                    apartment=apartment,
                    actor=people[who],
                    module=AuditEntry.Module.EXPENSES,
                    action=AuditEntry.Action.CREATED,
                    object_type="expenses.sharedexpense",
                    object_id=expense.pk,
                    object_label=what,
                    changes={},
                )

    def _cleaning(self, apartment: Apartment, people: list[User], today: date) -> None:
        """Four weeks from this Monday, the three duties rotating; this week's kitchen done."""
        duties = [
            CleaningDutyType.objects.create(
                apartment=apartment, name=name, color_hex=color, sort_order=i
            )
            for i, (name, color) in enumerate(DUTIES)
        ]
        monday = today - timedelta(days=today.weekday())
        for week in range(4):
            start = monday + timedelta(weeks=week)
            iso = start.isocalendar()
            slot = CleaningScheduleSlot.objects.create(
                apartment=apartment,
                week_start=start,
                week_end=start + timedelta(days=6),
                iso_year=iso.year,
                iso_week=iso.week,
            )
            for i, duty in enumerate(duties):
                done = week == 0 and i == 0
                assignment = CleaningTaskAssignment.objects.create(
                    schedule_slot=slot,
                    duty_type=duty,
                    status=CleaningTaskAssignment.Status.DONE
                    if done
                    else CleaningTaskAssignment.Status.PENDING,
                )
                assignment.assigned_users.add(people[(i + week) % len(people)])
