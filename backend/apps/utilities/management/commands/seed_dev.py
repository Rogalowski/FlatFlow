"""``manage.py seed_dev [--owner-email <email>] [--reset | --remove]``: three fictional apartments
to try the app out, on the developer's computer only (``DEBUG=True``).

One of every kind (stage 13), each with another role of the owner's account:

- a family he runs: more than a year of costs, a draft, a partner who manages some parts, a child
  without an account, cleaning weeks from Saturday, every kind of waste;
- flatmates, where he is one of them and manages the bills and the waste: his own bill is overdue,
  a cleaning swap waits for his answer, one person has no Internet, maintenance is switched off;
- a rental he does not live in: rents, a payment in part, a former tenant cut off, only the bills
  and the maintenance switched on.

Independent of ``seed_2026`` and ``seed_history``: it changes nothing in "Na Krzywka" and nothing in
the owner's account. Its apartments are known by ``ADDRESS``; ``--reset`` makes them anew (the dates
are relative to today), ``--remove`` only takes them away. The other people have accounts in the
reserved ``.invalid`` domain (they stay for the next run) and no mail is sent.
"""

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Language, User
from apps.accounts.services import create_person
from apps.apartments.access import get_membership
from apps.apartments.models import Apartment, ApartmentKind, ApartmentModule, Room, Tenancy
from apps.apartments.services import save_tenancy
from apps.cleaning.models import (
    CleaningDutyType,
    CleaningScheduleSlot,
    CleaningSwapRequest,
    CleaningTaskAssignment,
)
from apps.cleaning.schemas import SlotIn
from apps.cleaning.services import add_slot, week_of
from apps.expenses.models import SharedExpense
from apps.expenses.schemas import ExpenseIn
from apps.expenses.services import add_expense, equalize_join
from apps.maintenance.services import add_item, mark_done
from apps.utilities.management.commands.seed_demo import add_utilities, months_before
from apps.utilities.management.commands.seed_history import _resolve_target_owner
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    SharePayment,
    TenancyUtilityExclusion,
    UtilityService,
)
from apps.utilities.schemas import EntryIn, PaymentIn, PeriodIn, ReadingIn
from apps.utilities.services import billing
from apps.waste.models import WasteFraction, WastePickup

ADDRESS = "Dane testowe (seed_dev)"
FAMILY, FLAT, RENTAL = "Dom rodzinny (test)", "Współlokatorzy (test)", "Na wynajem (test)"
# key: name, last name, phone, language
PEOPLE = {
    "marta": ("Marta", "", "", Language.PL),
    "daria": ("Daria", "Lis", "+48600200301", Language.PL),
    "liam": ("Liam", "Byrne", "+48600200302", Language.EN),
    "nina": ("Nina", "Sowa", "+48600200303", Language.PL),
    "pawel": ("Paweł", "Bąk", "+48600200304", Language.PL),
}
CHILD = "Staś"
Module = ApartmentModule
Status = CleaningTaskAssignment.Status
# Usage by calendar month, January first
GAS = ("86.2", "78.4", "61", "34.5", "15.2", "9.8", "8.9", "9.1", "16.4", "41.7", "66.3", "82.5")
ELECTRICITY = ("182", "164", "158", "141", "133", "128", "136", "139", "142", "155", "169", "188")
FAMILY_MONTHS = 14  # the last one a draft; the charts have more than one year to compare
MONTHS = 5
DUTIES = [("Kuchnia", "#2D6A4F"), ("Łazienka", "#FFFFFF"), ("Odkurzanie", "#FACC15")]
FAMILY_MAINTENANCE: list[tuple[str, int | None, int | None, str]] = [  # days since done, interval
    ("Filtr w okapie", 75, 60, ""),  # overdue
    ("Przegląd pieca gazowego", 350, 365, "Serwis pieców, 600 200 300"),
    ("Czujnik czadu: test", 20, 180, ""),
    ("Kod do piwnicy: 0000", None, None, ""),  # a note
]
FAMILY_WASTE = [  # kind, name of its own, days to the first collection, weeks between them
    (WasteFraction.PLASTIC, "", 1, 2),
    (WasteFraction.PAPER, "", 1, 4),
    (WasteFraction.MIXED, "", 5, 2),
    (WasteFraction.BIO, "", 5, 1),
    (WasteFraction.GLASS, "", 12, 4),
    (WasteFraction.ASH, "", 19, 4),
    (WasteFraction.BULKY, "", 40, 26),
    (WasteFraction.OTHER, "Choinki", 9, 52),
]
FLAT_WASTE = [  # ends within three weeks: the one who runs it is asked for the next dates
    (WasteFraction.MIXED, "", 0, 1),
    (WasteFraction.PLASTIC, "", 3, 2),
]


@dataclass
class Bills:
    """The utilities of one apartment and the last state of its meters."""

    apartment: Apartment
    services: dict[str, UtilityService]
    meters: dict[str, Meter]
    values: dict[str, Decimal] = field(
        default_factory=lambda: {
            UtilityService.Code.GAS: Decimal("1520.4"),
            UtilityService.Code.ELECTRICITY: Decimal("30415"),
        }
    )


class Command(BaseCommand):
    help = "Seed three fictional apartments (family, flatmates, rental) for development."

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--owner-email", type=str, default=None)
        what = parser.add_mutually_exclusive_group()
        what.add_argument(
            "--reset", action="store_true", help="Make the three apartments anew, from today."
        )
        what.add_argument("--remove", action="store_true", help="Only take them away.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not settings.DEBUG:
            raise CommandError("seed_dev is only for a developer's computer (DEBUG=True).")
        with transaction.atomic():
            if options["reset"] or options["remove"]:
                self.stdout.write(f"Removed {self._remove()} test apartments")
            if options["remove"]:
                return
            if Apartment.objects.filter(address=ADDRESS).exists():
                self.stdout.write("The test apartments are already there (--reset: anew)")
                return
            email = _resolve_target_owner(options["owner_email"])
            owner = User.objects.filter(email=email).first()
            if owner is None:
                raise CommandError(f"Owner user {email} not found")
            today = timezone.localdate()
            people = {key: self._account(key) for key in PEOPLE}
            self._family(owner, people["marta"], today)
            self._flat(owner, people["daria"], people["liam"], today)
            self._rental(owner, people["nina"], people["pawel"], today)
        self.stdout.write(f"Seeded {FAMILY}, {FLAT} and {RENTAL} for {email}")
        self.stdout.write(
            "To see them as the others: " + ", ".join(p.email for p in people.values())
        )

    # --- The three apartments ------------------------------------------------------------------

    def _family(self, owner: User, marta: User, today: date) -> None:
        months = months_before(today, FAMILY_MONTHS)
        start = date(*months[0], 1)
        home = self._apartment(owner, FAMILY, ApartmentKind.FAMILY, week_starts_on=5)
        room = Room.objects.create(apartment=home, name="Dom", cost_weight=Decimal(1))
        child = create_person(CHILD, Language.PL)
        self._stay(room, owner, start, today)
        parts = [Module.EXPENSES, Module.CLEANING, Module.WASTE]
        self._stay(room, marta, start, today, manages=parts)
        self._stay(room, child, start, today)

        bills = Bills(home, *add_utilities(home, start))
        for month in months[:-1]:
            self._bill(bills, month, today)
        self._draft(home, months[-1])

        for days, who, amount, what in (
            (320, owner, "412.00", "Nowy odkurzacz"),
            (150, marta, "96.40", "Środki czystości"),
            (61, owner, "58.90", "Żarówki i bateria do pilota"),
            (18, marta, "134.20", "Pościel dla Stasia"),
        ):
            self._purchase(home, who, today - timedelta(days=days), amount, what)
        # Through the app's own service: the change log and the owner's bell have it
        add_expense(
            get_membership(marta, home.pk),
            marta,
            ExpenseIn(expense_date=today, amount=Decimal("73.15"), description="Zakupy na święta"),
            today,
        )

        kitchen, bathroom, vacuum = self._duties(home)
        week = week_of(home, today)
        self._week(
            home,
            week - timedelta(weeks=1),
            (kitchen, [owner], None, Status.DONE),
            (bathroom, [marta], None, Status.DONE),
            (vacuum, [child], None, Status.SKIPPED),
        )
        self._week(
            home,
            week,
            (kitchen, [owner], None, Status.PENDING),
            (bathroom, [marta], None, Status.DONE),
            (vacuum, [owner, child], today, Status.PENDING),
        )
        coming = week + timedelta(weeks=1)
        self._week(
            home,
            coming,
            (kitchen, [marta], None, Status.PENDING),
            (bathroom, [owner], None, Status.PENDING),
            (vacuum, [child], coming + timedelta(days=2), Status.PENDING),
        )
        add_slot(home, SlotIn(week_start=week + timedelta(weeks=2), is_skipped=True, note="Wyjazd"))

        for name, ago, interval, vendor in FAMILY_MAINTENANCE:
            add_item(
                home,
                owner,
                {
                    "name": name,
                    "last_done_date": None if ago is None else today - timedelta(days=ago),
                    "interval_days": interval,
                    "vendor_info": vendor,
                },
            )
        water = add_item(home, owner, {"name": "Filtr wody", "interval_days": 90})
        mark_done(water, today - timedelta(days=2), today, marta)
        self._waste(home, FAMILY_WASTE, today, days=365)

    def _flat(self, owner: User, daria: User, liam: User, today: date) -> None:
        months = months_before(today, MONTHS)
        start = date(*months[0], 1)
        flat = self._apartment(
            daria,
            FLAT,
            ApartmentKind.SHARED,
            modules=[Module.BILLING, Module.EXPENSES, Module.CLEANING, Module.WASTE],
            residents_see=Apartment.ResidentsSee.SHARES_AND_RENTS,
            theme_preset=Apartment.Theme.LOFT,
            bank_account_iban="PL61109010140000071219812874",
            bank_recipient_name="Daria Lis",
            blik_phone="+48600200301",
        )
        large, medium, small = (
            Room.objects.create(
                apartment=flat, name=name, cost_weight=Decimal(weight), sort_order=i
            )
            for i, (name, weight) in enumerate(
                (("Pokój duży", "0.4"), ("Pokój średni", "0.35"), ("Pokój mały", "0.25")), 1
            )
        )
        self._stay(medium, owner, start, today, manages=[Module.BILLING, Module.WASTE])
        self._stay(large, daria, start, today)
        joined = date(*months[1], 1)
        newcomer = self._stay(small, liam, joined, today)

        bills = Bills(flat, *add_utilities(flat, start))
        TenancyUtilityExclusion.objects.create(
            tenancy=newcomer,
            utility_service=bills.services[UtilityService.Code.INTERNET],
            valid_from=joined,
            reason="Własny Internet w telefonie",
        )
        for month in months[:-2]:
            self._bill(bills, month, today, paid={daria: None, owner: None, liam: None})
        overdue, newest = months[-2:]
        self._bill(bills, overdue, today, paid={daria: None, liam: Decimal("40.00")})
        self._bill(bills, newest, today, paid={daria: None}, due=today + timedelta(days=5))

        for days, who, amount, what in (
            (110, daria, "44.90", "Papier toaletowy x24"),
            (72, owner, "61.30", "Płyn do prania i kapsułki do zmywarki"),
            (30, daria, "25.00", "Worki na śmieci"),
        ):
            self._purchase(flat, who, today - timedelta(days=days), amount, what)
        equalize_join(flat, daria, liam.pk, today.year, today)
        add_expense(
            get_membership(liam, flat.pk),
            liam,
            ExpenseIn(
                expense_date=today, amount=Decimal("32.49"), description="Dish soap, sponges"
            ),
            today,
        )

        kitchen, bathroom, vacuum = self._duties(flat)
        week = week_of(flat, today)
        self._week(
            flat,
            week,
            (kitchen, [liam], None, Status.PENDING),
            (bathroom, [daria], None, Status.DONE),
            (vacuum, [owner], None, Status.PENDING),
        )
        # Liam has just handed the bathroom over: it is in the calendar, the owner answers
        _, handed, _ = self._week(
            flat,
            week + timedelta(weeks=1),
            (kitchen, [daria], None, Status.PENDING),
            (bathroom, [owner], None, Status.PENDING),
            (vacuum, [daria, liam], None, Status.PENDING),
        )
        CleaningSwapRequest.objects.create(
            apartment=flat,
            requester=liam,
            from_user=liam,
            target_user=owner,
            source_assignment=handed,
            message="I am away that week, could you take it?",
            applied_at=timezone.now(),
        )
        self._waste(flat, FLAT_WASTE, today, days=15)

    def _rental(self, owner: User, nina: User, pawel: User, today: date) -> None:
        months = months_before(today, MONTHS)
        start = date(*months[0], 1)
        rental = self._apartment(
            owner,
            RENTAL,
            ApartmentKind.RENTAL,
            modules=[Module.BILLING, Module.MAINTENANCE],
            theme_preset=Apartment.Theme.FOREST_HOUSE,
            bank_account_iban="PL27114020040000300201355387",
            bank_recipient_name="Wynajmujący (test)",
        )
        rooms = [
            Room.objects.create(
                apartment=rental,
                name=name,
                cost_weight=Decimal(weight),
                base_rent_monthly=Decimal(rent),
                sort_order=i,
            )
            for i, (name, weight, rent) in enumerate(
                (("Pokój z balkonem", "0.6", "1400.00"), ("Pokój od ulicy", "0.4", "1100.00")), 1
            )
        ]
        self._stay(rooms[0], nina, start, today, rent=rooms[0].base_rent_monthly)
        left = date(*months[1], 15)  # the room is empty since then: Nina pays the utilities alone
        self._stay(rooms[1], pawel, start, today, rent=rooms[1].base_rent_monthly, end=left)

        bills = Bills(rental, *add_utilities(rental, start))
        for month in months[:-2]:
            self._bill(bills, month, today, rent=True, paid={nina: None, pawel: None})
        self._bill(bills, months[-2], today, rent=True, paid={nina: Decimal("900.00")})
        self._draft(rental, months[-1], rent=True)
        add_item(
            rental,
            owner,
            {
                "name": "Przegląd instalacji gazowej",
                "last_done_date": today - timedelta(days=340),
                "interval_days": 365,
            },
        )

    # --- What they are made of -----------------------------------------------------------------

    def _account(self, key: str) -> User:
        name, last, phone, language = PEOPLE[key]
        email = f"{key}@dev.invalid"
        return User.objects.filter(email=email).first() or User.objects.create_user(
            email, display_name=name, last_name=last, phone=phone, preferred_language=language
        )

    def _apartment(self, owner: User, name: str, kind: str, **fields: Any) -> Apartment:
        return Apartment.objects.create(
            owner=owner, name=name, kind=kind, address=ADDRESS, **fields
        )

    def _stay(
        self,
        room: Room,
        person: User,
        start: date,
        today: date,
        *,
        manages: list[ApartmentModule] | None = None,
        rent: Decimal | None = None,
        end: date | None = None,
    ) -> Tenancy:
        """A stay; one with an ``end`` is over and cut off."""
        owns = person.pk == room.apartment.owner_id
        stay = Tenancy(
            apartment=room.apartment,
            room=room,
            user=person,
            role=Tenancy.Role.OWNER_RESIDENT if owns else Tenancy.Role.TENANT,
            start_date=start,
            end_date=end,
            monthly_rent=rent,
            status=Tenancy.Status.ARCHIVED if end else Tenancy.Status.ACTIVE,
            manages=[str(part) for part in manages or []],
            access_revoked=end is not None,
            access_revoked_at=timezone.now() if end else None,
        )
        if person.email.endswith(".invalid"):
            return save_tenancy(stay, today)  # with a colour nobody else has here
        stay.save()  # a real account keeps its colour: the real apartment shows it too
        return stay

    def _bill(
        self,
        bills: Bills,
        month: tuple[int, int],
        today: date,
        *,
        paid: dict[User, Decimal | None] | None = None,
        rent: bool = False,
        due: date | None = None,
    ) -> None:
        """A published month. ``paid``: who paid how much (``None``: everything)."""
        year, number = month
        read = min(date(year + number // 12, number % 12 + 1, 2), today)
        period = billing.create_period(
            bills.apartment,
            PeriodIn(year=year, month=number, reading_date=read, include_rent=rent),
        )
        growth = Decimal("0.9") if months_before(today, 12)[0] > month else Decimal(1)
        used = {
            UtilityService.Code.GAS: GAS[number - 1],
            UtilityService.Code.ELECTRICITY: ELECTRICITY[number - 1],
        }
        for code, service in bills.services.items():
            readings = []
            if meter := bills.meters.get(code):
                before = bills.values[code]
                after = before + (Decimal(used[UtilityService.Code(code)]) * growth).quantize(
                    Decimal("0.1")
                )
                readings = [ReadingIn(meter_id=meter.pk, value_before=before, value_after=after)]
                bills.values[code] = after
            billing.add_entry(period, EntryIn(utility_service_id=service.pk, readings=readings))
        noon = timezone.make_aware(datetime.combine(read, time(12)))
        billing.publish(period, due_date=due, now=min(noon, timezone.now()), notify_tenants=False)
        for share in period.shares.select_related("tenancy__user"):
            person = share.tenancy.user
            if paid is None or person not in paid:
                continue
            billing.add_payment(
                share,
                PaymentIn(
                    amount=paid[person] or share.grand_total,
                    paid_at=min(read + timedelta(days=3), today),
                    payment_method=SharePayment.Method.BLIK,
                ),
                bills.apartment.owner,
                notify_tenant=False,
            )

    def _draft(self, apartment: Apartment, month: tuple[int, int], rent: bool = False) -> None:
        """The last month with every utility, waiting for the meter readings."""
        year, number = month
        billing.create_period(
            apartment, PeriodIn(year=year, month=number, include_rent=rent, with_entries=True)
        )

    def _purchase(self, apartment: Apartment, who: User, day: date, amount: str, what: str) -> None:
        SharedExpense.objects.create(
            apartment=apartment,
            paid_by=who,
            created_by=who,
            expense_date=day,
            billing_year=day.year,
            amount=Decimal(amount),
            description=what,
        )

    def _duties(self, apartment: Apartment) -> list[CleaningDutyType]:
        return [
            CleaningDutyType.objects.create(
                apartment=apartment, name=name, color_hex=color, sort_order=i
            )
            for i, (name, color) in enumerate(DUTIES)
        ]

    def _week(
        self,
        apartment: Apartment,
        start: date,
        *plan: tuple[CleaningDutyType, list[User], date | None, str],
    ) -> list[CleaningTaskAssignment]:
        """A week of the calendar: (duty, people, day or the whole week, status)."""
        slot = add_slot(apartment, SlotIn(week_start=start))
        found = []
        for duty, people, day, status in plan:
            done = status == Status.DONE
            assignment = CleaningTaskAssignment.objects.create(
                schedule_slot=slot,
                duty_type=duty,
                assigned_date=day,
                status=status,
                completed_by=people[0] if done else None,
                completed_at=timezone.now() if done else None,
            )
            assignment.assigned_users.set(people)
            found.append(assignment)
        return found

    def _waste(
        self,
        apartment: Apartment,
        plan: list[tuple[WasteFraction, str, int, int]],
        today: date,
        days: int,
    ) -> None:
        WastePickup.objects.bulk_create(
            WastePickup(
                apartment=apartment,
                fraction=fraction,
                label=label,
                date=today + timedelta(days=ahead),
            )
            for fraction, label, first, weeks in plan
            for ahead in range(first, days, weeks * 7)
        )

    # --- Taking them away ----------------------------------------------------------------------

    def _remove(self) -> int:
        """Only the apartments of this command, with everything in them and the child's name; the
        rows that protect the others go first."""
        mine = Apartment.objects.filter(address=ADDRESS)
        ids = list(mine.values_list("pk", flat=True))
        covers = list(mine.exclude(cover_image="").values_list("cover_image", flat=True))
        nameless = User.objects.filter(has_account=False, tenancies__apartment__in=ids)
        children = list(nameless.values_list("pk", flat=True))
        BillingPeriod.objects.filter(apartment__in=ids).delete()
        SharedExpense.objects.filter(apartment__in=ids).delete()
        CleaningScheduleSlot.objects.filter(apartment__in=ids).delete()
        Tenancy.objects.filter(apartment__in=ids).delete()
        Apartment.objects.filter(pk__in=ids).delete()
        User.objects.filter(pk__in=children).delete()
        for cover in covers:
            transaction.on_commit(partial(default_storage.delete, cover))
        return len(ids)
