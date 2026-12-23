"""Three example apartments, one of every kind (stage 13), each with another role of the person who
looks at them: for the public demo (stage 14, ``services.py``) and for ``manage.py seed_dev``.

- a family he runs: more than a year of costs, a draft, a partner who manages some parts, a child
  without an account, cleaning weeks from Saturday, every kind of waste;
- flatmates, where he is one of them and manages the bills and the waste: his own bill is overdue,
  a cleaning swap waits for his answer, one person has no Internet, maintenance is switched off;
- a rental he does not live in: rents, a payment in part, a former tenant cut off, only the bills
  and the maintenance switched on.

The dates are relative to today. The texts are written in Polish and shown through ``say()``, which
needs the English one of each. Account and phone numbers do not exist (``PL04 0000...``,
``+48 000...``): nobody can send money to a stranger. No mail is sent.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from functools import partial
from typing import Any

from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from apps.accounts.models import Language, User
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
from apps.demo.utilities import EN as UTILITIES_EN
from apps.demo.utilities import add_utilities, months_before
from apps.expenses.models import SharedExpense
from apps.expenses.schemas import ExpenseIn
from apps.expenses.services import add_expense, equalize_join
from apps.maintenance.services import add_item, mark_done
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

FAMILY, FLAT, RENTAL = "Dom rodzinny", "Współlokatorzy", "Na wynajem"
# key: name, last name, phone, language
PEOPLE = {
    "marta": ("Marta", "", "", Language.PL),
    "daria": ("Daria", "Lis", "+48000000001", Language.PL),
    "liam": ("Liam", "Byrne", "+48000000002", Language.EN),
    "nina": ("Nina", "Sowa", "+48000000003", Language.PL),
    "pawel": ("Paweł", "Bąk", "+48000000004", Language.PL),
}
CHILD = "Staś"  # in the family by name only, no account
BANK_ACCOUNT = "PL04" + "0" * 24  # a valid checksum, a bank that does not exist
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
    ("Przegląd pieca gazowego", 350, 365, "Serwis pieców, 000 000 000"),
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
    (WasteFraction.OTHER, "Elektrośmieci", 9, 52),
]
FLAT_WASTE = [  # ends within three weeks: the one who runs it is asked for the next dates
    (WasteFraction.MIXED, "", 0, 1),
    (WasteFraction.PLASTIC, "", 3, 2),
]

EN = UTILITIES_EN | {
    FAMILY: "Family home",
    FLAT: "Shared flat",
    RENTAL: "Rental flat",
    "Dom": "Home",
    "Pokój duży": "Large room",
    "Pokój średni": "Medium room",
    "Pokój mały": "Small room",
    "Pokój z balkonem": "Room with a balcony",
    "Pokój od ulicy": "Street-side room",
    "Wynajmujący": "Landlord",
    "Kuchnia": "Kitchen",
    "Łazienka": "Bathroom",
    "Odkurzanie": "Vacuuming",
    "Wyjazd": "Away",
    "Nowy odkurzacz": "New vacuum cleaner",
    "Środki czystości": "Cleaning supplies",
    "Żarówki i bateria do pilota": "Light bulbs, a battery for the remote",
    "Pościel dla Stasia": "Bed linen for Staś",
    "Zakupy na weekend": "Weekend shopping",
    "Papier toaletowy x24": "Toilet paper x24",
    "Płyn do prania i kapsułki do zmywarki": "Laundry detergent, dishwasher tablets",
    "Worki na śmieci": "Bin bags",
    "Własny Internet w telefonie": "Uses mobile Internet",
    "Filtr w okapie": "Cooker hood filter",
    "Przegląd pieca gazowego": "Gas boiler inspection",
    "Serwis pieców, 000 000 000": "Boiler service, 000 000 000",
    "Czujnik czadu: test": "Carbon monoxide alarm: test",
    "Kod do piwnicy: 0000": "Basement code: 0000",
    "Filtr wody": "Water filter",
    "Przegląd instalacji gazowej": "Gas installation inspection",
    "Elektrośmieci": "E-waste",
}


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


class Sample:
    """``Sample(owner, person, today).build()``. ``person(key)`` gives the account of one of
    ``PEOPLE``, or the child without an account for ``CHILD``; ``address`` and ``suffix`` (of the
    names) are how ``seed_dev`` tells its apartments from the real ones."""

    def __init__(
        self,
        owner: User,
        person: Callable[[str], User],
        today: date,
        *,
        language: str = Language.PL,
        address: str = "",
        suffix: str = "",
    ) -> None:
        self.owner = owner
        self.person = person
        self.today = today
        self.language = language
        self.address = address
        self.suffix = suffix

    def build(self) -> None:
        self._family(self.person("marta"), self.person(CHILD))
        self._flat(self.person("daria"), self.person("liam"))
        self._rental(self.person("nina"), self.person("pawel"))

    def say(self, text: str) -> str:
        return EN[text] if text and self.language == Language.EN else text

    # --- The three apartments ------------------------------------------------------------------

    def _family(self, marta: User, child: User) -> None:
        owner, today = self.owner, self.today
        months = months_before(today, FAMILY_MONTHS)
        start = date(*months[0], 1)
        home = self._apartment(owner, FAMILY, ApartmentKind.FAMILY, week_starts_on=5)
        room = Room.objects.create(apartment=home, name=self.say("Dom"), cost_weight=Decimal(1))
        self._stay(room, owner, start)
        parts = [Module.EXPENSES, Module.CLEANING, Module.WASTE]
        self._stay(room, marta, start, manages=parts)
        self._stay(room, child, start)

        bills = Bills(home, *add_utilities(home, start, self.say))
        for month in months[:-1]:
            self._bill(bills, month)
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
            ExpenseIn(
                expense_date=today,
                amount=Decimal("73.15"),
                description=self.say("Zakupy na weekend"),
            ),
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
        add_slot(
            home,
            SlotIn(week_start=week + timedelta(weeks=2), is_skipped=True, note=self.say("Wyjazd")),
        )

        for name, ago, interval, vendor in FAMILY_MAINTENANCE:
            add_item(
                home,
                owner,
                {
                    "name": self.say(name),
                    "last_done_date": None if ago is None else today - timedelta(days=ago),
                    "interval_days": interval,
                    "vendor_info": self.say(vendor),
                },
            )
        water = add_item(home, owner, {"name": self.say("Filtr wody"), "interval_days": 90})
        mark_done(water, today - timedelta(days=2), today, marta)
        self._waste(home, FAMILY_WASTE, days=365)

    def _flat(self, daria: User, liam: User) -> None:
        owner, today = self.owner, self.today
        months = months_before(today, MONTHS)
        start = date(*months[0], 1)
        flat = self._apartment(
            daria,
            FLAT,
            ApartmentKind.SHARED,
            modules=[Module.BILLING, Module.EXPENSES, Module.CLEANING, Module.WASTE],
            residents_see=Apartment.ResidentsSee.SHARES_AND_RENTS,
            theme_preset=Apartment.Theme.LOFT,
            bank_account_iban=BANK_ACCOUNT,
            bank_recipient_name="Daria Lis",
            blik_phone=daria.phone,
        )
        large, medium, small = (
            Room.objects.create(
                apartment=flat, name=self.say(name), cost_weight=Decimal(weight), sort_order=i
            )
            for i, (name, weight) in enumerate(
                (("Pokój duży", "0.4"), ("Pokój średni", "0.35"), ("Pokój mały", "0.25")), 1
            )
        )
        self._stay(medium, owner, start, manages=[Module.BILLING, Module.WASTE])
        self._stay(large, daria, start)
        joined = date(*months[1], 1)
        newcomer = self._stay(small, liam, joined)

        bills = Bills(flat, *add_utilities(flat, start, self.say))
        TenancyUtilityExclusion.objects.create(
            tenancy=newcomer,
            utility_service=bills.services[UtilityService.Code.INTERNET],
            valid_from=joined,
            reason=self.say("Własny Internet w telefonie"),
        )
        for month in months[:-2]:
            self._bill(bills, month, paid={daria: None, owner: None, liam: None})
        overdue, newest = months[-2:]
        self._bill(bills, overdue, paid={daria: None, liam: Decimal("40.00")})
        self._bill(bills, newest, paid={daria: None}, due=today + timedelta(days=5))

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
        self._waste(flat, FLAT_WASTE, days=15)

    def _rental(self, nina: User, pawel: User) -> None:
        owner, today = self.owner, self.today
        months = months_before(today, MONTHS)
        start = date(*months[0], 1)
        rental = self._apartment(
            owner,
            RENTAL,
            ApartmentKind.RENTAL,
            modules=[Module.BILLING, Module.MAINTENANCE],
            theme_preset=Apartment.Theme.FOREST_HOUSE,
            bank_account_iban=BANK_ACCOUNT,
            bank_recipient_name=self.say("Wynajmujący"),
        )
        rooms = [
            Room.objects.create(
                apartment=rental,
                name=self.say(name),
                cost_weight=Decimal(weight),
                base_rent_monthly=Decimal(rent),
                sort_order=i,
            )
            for i, (name, weight, rent) in enumerate(
                (("Pokój z balkonem", "0.6", "1400.00"), ("Pokój od ulicy", "0.4", "1100.00")), 1
            )
        ]
        self._stay(rooms[0], nina, start, rent=rooms[0].base_rent_monthly)
        left = date(*months[1], 15)  # the room is empty since then: Nina pays the utilities alone
        self._stay(rooms[1], pawel, start, rent=rooms[1].base_rent_monthly, end=left)

        bills = Bills(rental, *add_utilities(rental, start, self.say))
        for month in months[:-2]:
            self._bill(bills, month, rent=True, paid={nina: None, pawel: None})
        self._bill(bills, months[-2], rent=True, paid={nina: Decimal("900.00")})
        self._draft(rental, months[-1], rent=True)
        add_item(
            rental,
            owner,
            {
                "name": self.say("Przegląd instalacji gazowej"),
                "last_done_date": today - timedelta(days=340),
                "interval_days": 365,
            },
        )

    # --- What they are made of -----------------------------------------------------------------

    def _apartment(self, owner: User, name: str, kind: str, **fields: Any) -> Apartment:
        return Apartment.objects.create(
            owner=owner,
            name=self.say(name) + self.suffix,
            kind=kind,
            address=self.address,
            **fields,
        )

    def _stay(
        self,
        room: Room,
        person: User,
        start: date,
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
            return save_tenancy(stay, self.today)  # with a colour nobody else has here
        stay.save()  # a real account keeps its colour: the real apartment shows it too
        return stay

    def _bill(
        self,
        bills: Bills,
        month: tuple[int, int],
        *,
        paid: dict[User, Decimal | None] | None = None,
        rent: bool = False,
        due: date | None = None,
    ) -> None:
        """A published month. ``paid``: who paid how much (``None``: everything)."""
        today, (year, number) = self.today, month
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
            description=self.say(what),
        )

    def _duties(self, apartment: Apartment) -> list[CleaningDutyType]:
        return [
            CleaningDutyType.objects.create(
                apartment=apartment, name=self.say(name), color_hex=color, sort_order=i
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
        days: int,
    ) -> None:
        WastePickup.objects.bulk_create(
            WastePickup(
                apartment=apartment,
                fraction=fraction,
                label=self.say(label),
                date=self.today + timedelta(days=ahead),
            )
            for fraction, label, first, weeks in plan
            for ahead in range(first, days, weeks * 7)
        )


def wipe(apartments: QuerySet[Apartment]) -> int:
    """Delete the apartments with everything in them and the people without an account; the rows
    that protect the others go first, the cover files once the rows are gone for good. For
    fictional apartments only: a real one is never deleted with its history."""
    ids = list(apartments.values_list("pk", flat=True))
    covers = list(apartments.exclude(cover_image="").values_list("cover_image", flat=True))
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
