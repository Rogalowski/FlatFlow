"""Seed historical 2024-2025 data for the 'Na Krzywka' apartment from built-in Python data."""

import argparse
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.apartments import services as apt_services
from apps.apartments.models import Apartment, Tenancy
from apps.cleaning.models import CleaningDutyType, CleaningScheduleSlot, CleaningTaskAssignment
from apps.expenses.models import SharedExpense
from apps.utilities.management.commands.seed_2026 import (
    APARTMENT,
    DUTIES,
    Code,
    Kind,
    _resolve_owner_email,
)
from apps.utilities.models import (
    BillingPeriod,
    Meter,
    SharePayment,
    SplitMethod,
    TariffComponent,
    TariffVersion,
    UtilityService,
)
from apps.utilities.schemas import ComponentIn, EntryIn, PaymentIn, PeriodIn, ReadingIn
from apps.utilities.services import billing, catalog

SUPPORTED_YEARS = (2024, 2025)
WARSAW = ZoneInfo("Europe/Warsaw")
_ASCII_PL = str.maketrans("ąćęłńóśźż", "acelnoszz")

_MONTH_NUMBERS = {
    "STYCZEŃ": 1,
    "LUTY": 2,
    "MARZEC": 3,
    "KWIECIEŃ": 4,
    "MAJ": 5,
    "CZERWIEC": 6,
    "LIPIEC": 7,
    "SIERPIEŃ": 8,
    "WRZESIEŃ": 9,
    "PAŹDZIERNIK": 10,
    "LISTOPAD": 11,
    "GRUDZIEŃ": 12,
}
_MISSING_PURCHASE_DATES = {
    (2025, 3): date(2025, 3, 10),
    (2025, 5): date(2025, 5, 15),
    (2025, 9): date(2025, 9, 15),
}


@dataclass(frozen=True)
class TariffSpec:
    code: str
    name: str
    valid_from: date
    valid_to: date
    vat: str
    conv: str
    components: tuple[tuple[str, TariffComponent.Kind, str], ...]


@dataclass(frozen=True)
class PeriodSpec:
    month: int
    reading_date: date
    note: str
    readings: dict[str, list[tuple[Decimal, Decimal]]]
    period_type: BillingPeriod.Type = BillingPeriod.Type.FULL_MONTH
    date_from: date | None = None
    date_to: date | None = None
    overrides: dict[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class YearDataset:
    year: int
    tariffs: tuple[TariffSpec, ...]
    months: list[PeriodSpec]
    purchases: list[tuple[date, str, Decimal, str]]
    weeks: list[tuple[date, str]]


def _d(val: object) -> Decimal:
    if val is None:
        raise CommandError("Expected numeric meter reading cell, got empty cell")
    return Decimal(str(val).strip())


# Historical 2024-2025 tariffs used EQUAL split (BY_ROOM_WEIGHT starts in 2026).
_ELEC_VAR_24_H1 = (
    ("Energia czynna", Kind.VARIABLE_UNIT, "0.4142"),
    ("Sieciowa zmienna", Kind.VARIABLE_UNIT, "0.1745"),
    ("Kogeneracyjna", Kind.VARIABLE_UNIT, "0.00618"),
    ("Jakościowa", Kind.VARIABLE_UNIT, "0.0095"),
)
_ELEC_FIX_24_H1 = (
    ("Sieciowa stała", Kind.FIXED_MONTHLY_FLAT, "4.66"),
    ("Handlowa", Kind.FIXED_MONTHLY_FLAT, "13.98"),
    ("Przejściowa", Kind.FIXED_MONTHLY_FLAT, "0.02"),
    ("Mocowa (<500 kWh)", Kind.FIXED_MONTHLY_FLAT, "2.66"),
    ("Abonamentowa", Kind.FIXED_MONTHLY_FLAT, "3.84"),
)
_ELEC_VAR_24_H2 = (
    ("Energia czynna", Kind.VARIABLE_UNIT, "0.505"),
    ("Sieciowa zmienna", Kind.VARIABLE_UNIT, "0.2486"),
    ("Kogeneracyjna", Kind.VARIABLE_UNIT, "0.00618"),
    ("Jakościowa", Kind.VARIABLE_UNIT, "0.0314"),
)
_ELEC_FIX_24_H2 = (
    ("Sieciowa stała", Kind.FIXED_MONTHLY_FLAT, "7.25"),
    ("Handlowa", Kind.FIXED_MONTHLY_FLAT, "13.98"),
    ("Przejściowa", Kind.FIXED_MONTHLY_FLAT, "0.02"),
    ("Mocowa (<500 kWh)", Kind.FIXED_MONTHLY_FLAT, "2.66"),
    ("Abonamentowa", Kind.FIXED_MONTHLY_FLAT, "3.84"),
)

_TARIFFS_2024: tuple[TariffSpec, ...] = (
    TariffSpec(
        Code.ELECTRICITY,
        "G11 2024 I (Mar-Cze)",
        date(2024, 3, 1),
        date(2024, 6, 30),
        "0.23",
        "1",
        _ELEC_VAR_24_H1 + _ELEC_FIX_24_H1,
    ),
    TariffSpec(
        Code.ELECTRICITY,
        "G11 2024 II (Lip-Gru)",
        date(2024, 7, 1),
        date(2024, 12, 31),
        "0.23",
        "1",
        _ELEC_VAR_24_H2 + _ELEC_FIX_24_H2,
    ),
    TariffSpec(
        Code.GAS,
        "W-2.12T 2024 I (Mar-Cze)",
        date(2024, 3, 1),
        date(2024, 6, 30),
        "0.23",
        "11.533",
        (
            ("Paliwo gazowe", Kind.VARIABLE_UNIT, "0.2002"),
            ("Dystrybucyjna zmienna", Kind.VARIABLE_UNIT, "0.0362"),
            ("Dystrybucyjna stała", Kind.FIXED_MONTHLY_PRORATED, "9.59"),
            ("Abonamentowa", Kind.FIXED_MONTHLY_PRORATED, "8.67"),
        ),
    ),
    TariffSpec(
        Code.GAS,
        "W-2.12T 2024 II (Lip-Gru)",
        date(2024, 7, 1),
        date(2024, 12, 31),
        "0.23",
        "11.533",
        (
            ("Paliwo gazowe", Kind.VARIABLE_UNIT, "0.239"),
            ("Dystrybucyjna zmienna", Kind.VARIABLE_UNIT, "0.0455"),
            ("Dystrybucyjna stała", Kind.FIXED_MONTHLY_PRORATED, "9.59"),
            ("Abonamentowa", Kind.FIXED_MONTHLY_PRORATED, "12.42"),
        ),
    ),
    TariffSpec(
        Code.WATER,
        "Woda 2024",
        date(2024, 3, 1),
        date(2024, 12, 31),
        "0",
        "1",
        (("Zimna woda i ścieki", Kind.VARIABLE_UNIT, "14.79"),),
    ),
    TariffSpec(
        Code.TRASH,
        "Śmieci 2024 I (Mar-Lis)",
        date(2024, 3, 1),
        date(2024, 11, 30),
        "0",
        "1",
        (("Stawka za osobę", Kind.PER_PERSON, "10.30"),),
    ),
    TariffSpec(
        Code.TRASH,
        "Śmieci 2024 II (Gru)",
        date(2024, 12, 1),
        date(2024, 12, 31),
        "0",
        "1",
        (("Stawka za osobę", Kind.PER_PERSON, "10.80"),),
    ),
    TariffSpec(
        Code.INTERNET,
        "Internet 2024 I (Mar-Lis)",
        date(2024, 3, 1),
        date(2024, 11, 30),
        "0",
        "1",
        (("Abonament", Kind.FIXED_MONTHLY_PRORATED, "70.00"),),
    ),
    TariffSpec(
        Code.INTERNET,
        "Internet 2024 II (Gru)",
        date(2024, 12, 1),
        date(2024, 12, 31),
        "0",
        "1",
        (("Abonament", Kind.FIXED_MONTHLY_PRORATED, "60.00"),),
    ),
)

_TARIFFS_2025: tuple[TariffSpec, ...] = (
    TariffSpec(
        Code.ELECTRICITY,
        "G11 2025 (równo)",
        date(2025, 1, 1),
        date(2025, 12, 31),
        "0.23",
        "1",
        _ELEC_VAR_24_H2 + _ELEC_FIX_24_H2,
    ),
    TariffSpec(
        Code.GAS,
        "W-2.12T 2025 (równo)",
        date(2025, 1, 1),
        date(2025, 12, 31),
        "0.23",
        "11.533",
        (
            ("Paliwo gazowe", Kind.VARIABLE_UNIT, "0.239"),
            ("Dystrybucyjna zmienna", Kind.VARIABLE_UNIT, "0.05682"),
            ("Dystrybucyjna stała", Kind.FIXED_MONTHLY_PRORATED, "15.49"),
            ("Abonamentowa", Kind.FIXED_MONTHLY_PRORATED, "8.81"),
        ),
    ),
    TariffSpec(
        Code.WATER,
        "Woda 2025",
        date(2025, 1, 1),
        date(2025, 12, 31),
        "0",
        "1",
        (("Zimna woda i ścieki", Kind.VARIABLE_UNIT, "15.62"),),
    ),
    TariffSpec(
        Code.TRASH,
        "Śmieci 2025",
        date(2025, 1, 1),
        date(2025, 12, 31),
        "0",
        "1",
        (("Stawka za osobę", Kind.PER_PERSON, "10.80"),),
    ),
    TariffSpec(
        Code.INTERNET,
        "Internet 2025",
        date(2025, 1, 1),
        date(2025, 12, 31),
        "0",
        "1",
        (("Abonament", Kind.FIXED_MONTHLY_PRORATED, "60.00"),),
    ),
)


def _m(
    month: int,
    reading_day: date,
    e: tuple[str, str],
    g: tuple[str, str],
    w1: tuple[str, str],
    w2: tuple[str, str],
    *,
    note: str = "",
    period_type: BillingPeriod.Type = BillingPeriod.Type.FULL_MONTH,
    date_from: date | None = None,
    date_to: date | None = None,
    overrides: dict[str, Decimal] | None = None,
) -> PeriodSpec:
    return PeriodSpec(
        month=month,
        reading_date=reading_day,
        note=note,
        period_type=period_type,
        date_from=date_from,
        date_to=date_to,
        overrides=overrides or {},
        readings={
            Code.ELECTRICITY: [(_d(e[0]), _d(e[1]))],
            Code.GAS: [(_d(g[0]), _d(g[1]))],
            Code.WATER: [(_d(w1[0]), _d(w1[1])), (_d(w2[0]), _d(w2[1]))],
        },
    )


def _trash_3_override(amount: str) -> dict[str, Decimal]:
    """Co-op trash fee was fixed for 3 declared residents even when Pokój 2 was vacant."""
    return {Code.TRASH: Decimal(amount)}


_BUILTIN_2024_MONTHS: list[PeriodSpec] = [
    _m(
        3,
        date(2024, 4, 6),
        ("3766.1", "3913.5"),
        ("1878.0", "1990.0"),
        ("409.6", "412.5"),
        ("226", "226"),
        note="Start rozliczeń licznikowych (Marzec 2024); Jacek 100%, śmieci ryczałt 30,90 zł.",
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        4,
        date(2024, 5, 2),
        ("3913.5", "3995.6"),
        ("1990.0", "2023.9"),
        ("412.5", "420.2"),
        ("226", "226"),
        note="Wprowadzka Mikołaja (Pokój 3); śmieci ryczałt 30,90 zł.",
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        5,
        date(2024, 6, 2),
        ("3995.6", "4085.7"),
        ("2023.9", "2028.7"),
        ("420.2", "422"),
        ("226", "226"),
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        6,
        date(2024, 7, 2),
        ("4085.7", "4168.2"),
        ("2028.7", "2033.1"),
        ("422", "423.69"),
        ("226", "226.4"),
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        7,
        date(2024, 8, 2),
        ("4168.2", "4259.6"),
        ("2033.1", "2036.91"),
        ("423.69", "425.36"),
        ("226.4", "228.17"),
        note="Podwyżka taryf prądu i gazu od lipca 2024.",
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        8,
        date(2024, 9, 2),
        ("4259.6", "4345.8"),
        ("2036.91", "2040.7"),
        ("425.36", "427"),
        ("228.17", "230.1"),
        overrides=_trash_3_override("30.90"),
    ),
    _m(
        9,
        date(2024, 10, 2),
        ("4345.8", "4481.8"),
        ("2040.7", "2050.9"),
        ("427", "430"),
        ("230.1", "232.59"),
        note="Wprowadzka Łukasza (Pokój 2).",
    ),
    _m(
        10,
        date(2024, 11, 2),
        ("4481.8", "4650.0"),
        ("2050.9", "2104.0"),
        ("430", "434"),
        ("232.59", "235"),
    ),
    _m(
        11,
        date(2024, 11, 18),
        ("4650.0", "4729.9"),
        ("2104.0", "2159.5"),
        ("434", "435.97"),
        ("235", "236.59"),
        note=(
            "Wyprowadzka Łukasza (18.11.2024); stała opłata prądu i śmieci za XI w tym podokresie."
        ),
        period_type=BillingPeriod.Type.MOVE_OUT,
        date_from=date(2024, 11, 1),
        date_to=date(2024, 11, 18),
        overrides={Code.TRASH: Decimal("30.90")},
    ),
    _m(
        11,
        date(2024, 12, 2),
        ("4729.9", "4781.3"),
        ("2159.5", "2207.8"),
        ("435.97", "436.6"),
        ("236.59", "237.3"),
        note=(
            "Po wyprowadzce Łukasza (bez powtórzonych opłat stałych prądu i śmieci z podokresu I)."
        ),
        period_type=BillingPeriod.Type.PARTIAL_SUBPERIOD,
        date_from=date(2024, 11, 19),
        date_to=date(2024, 11, 30),
        overrides={Code.ELECTRICITY: Decimal("50.02"), Code.TRASH: Decimal("0.00")},
    ),
    _m(
        12,
        date(2025, 1, 2),
        ("4781.3", "4893.0"),
        ("2207.8", "2304.6"),
        ("436.6", "438.1"),
        ("237.3", "238.7"),
        note="Zmiana stawki śmieci na 10,80 zł/os (ryczałt 32,40 zł) i internetu na 60 zł.",
        overrides=_trash_3_override("32.40"),
    ),
]

_BUILTIN_2025_MONTHS: list[PeriodSpec] = [
    _m(
        1,
        date(2025, 2, 2),
        ("4893.0", "5026.7"),
        ("2304.6", "2437.37"),
        ("438.1", "440.25"),
        ("238.7", "240.59"),
    ),
    _m(
        2,
        date(2025, 3, 2),
        ("5026.7", "5138.0"),
        ("2437.37", "2558.0"),
        ("440.25", "441"),
        ("240.59", "242"),
    ),
    _m(
        3,
        date(2025, 4, 2),
        ("5138.0", "5243.5"),
        ("2558.0", "2613.7"),
        ("441", "443.5"),
        ("242", "244.46"),
    ),
    _m(
        4,
        date(2025, 5, 2),
        ("5243.5", "5348.7"),
        ("2613.7", "2635.76"),
        ("443.5", "445.25"),
        ("244.46", "246.67"),
    ),
    _m(
        5,
        date(2025, 6, 2),
        ("5348.7", "5443.4"),
        ("2635.76", "2640.6"),
        ("445.25", "447"),
        ("246.67", "249"),
    ),
    _m(
        6,
        date(2025, 7, 2),
        ("5443.4", "5548.3"),
        ("2640.6", "2645.0"),
        ("447", "448.6"),
        ("249", "252"),
    ),
    _m(
        7,
        date(2025, 8, 2),
        ("5548.3", "5675.7"),
        ("2645.0", "2650.7"),
        ("448.6", "450.9"),
        ("252", "255.2"),
    ),
    _m(
        8,
        date(2025, 9, 2),
        ("5675.7", "5793.0"),
        ("2650.7", "2655.17"),
        ("450.9", "452.79"),
        ("255.2", "258"),
    ),
    _m(
        9,
        date(2025, 10, 2),
        ("5793.0", "5892.5"),
        ("2655.17", "2660.0"),
        ("452.79", "454.4"),
        ("258", "260.8"),
    ),
    _m(
        10,
        date(2025, 11, 2),
        ("5892.5", "6011.7"),
        ("2660.0", "2702.0"),
        ("454.4", "456.4"),
        ("260.8", "264.2"),
    ),
    _m(
        11,
        date(2025, 12, 2),
        ("6011.7", "6123.5"),
        ("2702.0", "2780.9"),
        ("456.1", "456.1"),
        ("264.5", "265.9"),
        note=(
            "Korekta odczytu Wodomierza 1 (w arkuszu 456.4 -> 456.1; zachowano zużycie 1,4 m3); "
            "śmieci ryczałt 32,40 zł przy wakacie Pokoju 2."
        ),
        overrides=_trash_3_override("32.40"),
    ),
    _m(
        12,
        date(2026, 1, 2),
        ("6123.5", "6260.0"),
        ("2780.9", "2920.0"),
        ("456.1", "461"),
        ("265.9", "268.5"),
    ),
]

# Clean purchases only (without Saldo z poprzedniego roku / Wprowadzka budget entries).
_BUILTIN_2024_PURCHASES: list[tuple[date, str, Decimal, str]] = [
    (date(2024, 4, 17), "Jacek", Decimal("51.69"), "15x Zawieszki WC (promka na allgro ;)"),
    (
        date(2024, 4, 22),
        "Mikołaj",
        Decimal("12.99"),
        "Ręczniki kuchenne duże i długie (promka w Auchan)",
    ),
    (
        date(2024, 4, 22),
        "Mikołaj",
        Decimal("84.99"),
        "Wkłady do filrta 10 szt (dobra oferta, wychodzi 8,50 zł/szt)",
    ),
    (
        date(2024, 5, 9),
        "Mikołaj",
        Decimal("20.99"),
        "Papier 24 rolki III warstwy (87 groszy za rolkę)",
    ),
    (date(2024, 5, 14), "Jacek", Decimal("26.99"), "plyn do naczyń 5l"),
    (date(2024, 5, 19), "Jacek", Decimal("4.50"), "ściereczki nawilżane"),
    (date(2024, 6, 11), "Jacek", Decimal("46.40"), "400 worków 60l"),
    (date(2024, 6, 13), "Jacek", Decimal("12.99"), "Ręcznik kuchenny duży"),
    (date(2024, 8, 5), "Mikołaj", Decimal("10.99"), "Ręcznik papierowy kuchenny"),
    (date(2024, 8, 5), "Mikołaj", Decimal("3.50"), "Ściereczki kuchenne"),
    (date(2024, 8, 17), "Mikołaj", Decimal("75.98"), "Wkłady do filtra 10 sztuk (5+5)"),
    (date(2024, 8, 17), "Mikołaj", Decimal("4.00"), "Żel do WC"),
    (date(2024, 8, 24), "Jacek", Decimal("11.00"), "papier kuchenny Foxy"),
    (date(2024, 9, 3), "Mikołaj", Decimal("6.00"), "4x ręczniki papierowe (zestaw 2+2)"),
    (
        date(2024, 9, 13),
        "Jacek",
        Decimal("70.60"),
        "2 x 40 rolek sraj-taśmy (3 warstwowy, po 11,55 m)",
    ),
    (date(2024, 10, 1), "Mikołaj", Decimal("9.00"), "Płyn do naczyń 1,4l"),
    (date(2024, 10, 3), "Łukasz", Decimal("89.00"), "Tornado ręczniki"),
    (
        date(2024, 10, 7),
        "Jacek",
        Decimal("12.00"),
        "Zapach Airwick na gniazdko (korytarz) - 120 dni",
    ),
    (date(2024, 10, 11), "Jacek", Decimal("5.00"), "Spray do szyb i luster"),
    (date(2024, 10, 24), "Mikołaj", Decimal("8.00"), "Chusteczki nawilżane 2x80 szt"),
]

_BUILTIN_2025_PURCHASES: list[tuple[date, str, Decimal, str]] = [
    (date(2025, 1, 4), "Jacek", Decimal("12.00"), "odświeżacz powietrza glade"),
    (date(2025, 1, 15), "Mikołaj", Decimal("5.49"), "Domestos 1l (kupon)"),
    (date(2025, 1, 22), "Mikołaj", Decimal("11.99"), "Mydło antybakteryjne 5l"),
    (date(2025, 1, 29), "Jacek", Decimal("7.75"), "Spray Sidolin do szyb"),
    (date(2025, 3, 10), "Jacek", Decimal("24.00"), "2x cilit bank odkamieniacz spray"),
    (date(2025, 3, 18), "Jacek", Decimal("12.00"), "zapach airwick na korytarzu"),
    (date(2025, 5, 15), "Mikołaj", Decimal("57.00"), "Papier toaletowy 16 rolek x 3 opakowania"),
    (date(2025, 5, 15), "Mikołaj", Decimal("9.00"), "Odświeżacz powietrza 400ml"),
    (date(2025, 5, 15), "Mikołaj", Decimal("8.00"), "Mleczko Cif"),
    (date(2025, 6, 6), "Jacek", Decimal("44.64"), "6x reczniki papierowe"),
    (date(2025, 6, 6), "Mikołaj", Decimal("23.00"), "Worki wytrzymałe strong 120l 50 szt"),
    (date(2025, 6, 6), "Mikołaj", Decimal("8.00"), "Płyn do szyb 0,5l"),
    (date(2025, 7, 2), "Jacek", Decimal("19.61"), "Mydło w płynie 5l oliwkowe"),
    (date(2025, 7, 2), "Mikołaj", Decimal("6.99"), "Chusteczki nawilażane do czyszczszenia"),
    (date(2025, 7, 2), "Mikołaj", Decimal("83.40"), "filtry do dzbanka 8+2"),
    (date(2025, 7, 14), "Jacek", Decimal("11.00"), "2x 750ml płyn do szyb domol"),
    (
        date(2025, 8, 28),
        "Jacek",
        Decimal("42.87"),
        "3x ELFI PAPIER TOALETOWY BEZZAPACHOWY 16 ROLEK 304 METRY",
    ),
    (
        date(2025, 8, 28),
        "Jacek",
        Decimal("13.68"),
        "2x SŁONIK RĘCZNIK PAPIEROWY KUCHENNY 2 WARSTWY 300 LISTKÓW",
    ),
    (date(2025, 9, 15), "Mikołaj", Decimal("9.00"), "Odświeżacz powietrza do toalety 400 ml"),
    (date(2025, 9, 15), "Mikołaj", Decimal("5.60"), "Chusteczki nawilżane do czyszczenia"),
    (date(2025, 10, 14), "Jacek", Decimal("62.00"), "16x zawieszki wc tytan"),
]

_2024_WEEK_NAMES: tuple[str, ...] = (
    *("NIKT",) * 13,
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Łukasz",
    "Łukasz",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
)

_2025_WEEK_NAMES: tuple[str, ...] = (
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "NIKT",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "NIKT",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Mikołaj",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "Jacek",
    "Mikołaj",
    "Mikołaj",
    "Jacek",
    "NIKT",
)


def _iso_weeks(year: int, names: tuple[str, ...]) -> list[tuple[date, str]]:
    return [(date.fromisocalendar(year, idx, 1), who) for idx, who in enumerate(names, start=1)]


def builtin_dataset(year: int) -> YearDataset:
    if year == 2024:
        return YearDataset(
            year=2024,
            tariffs=_TARIFFS_2024,
            months=_BUILTIN_2024_MONTHS,
            purchases=_BUILTIN_2024_PURCHASES,
            weeks=_iso_weeks(2024, _2024_WEEK_NAMES),
        )
    if year == 2025:
        return YearDataset(
            year=2025,
            tariffs=_TARIFFS_2025,
            months=_BUILTIN_2025_MONTHS,
            purchases=_BUILTIN_2025_PURCHASES,
            weeks=_iso_weeks(2025, _2025_WEEK_NAMES),
        )
    raise CommandError(f"Unsupported historical year: {year}")


def _parse_water_pair(formula: Any) -> tuple[Decimal, Decimal]:
    if not isinstance(formula, str) or not formula.startswith("="):
        raise CommandError(f"Expected water sum formula, got {formula!r}")
    parts = [Decimal(p.strip()) for p in formula[1:].split("+")]
    if len(parts) != 2:
        raise CommandError(f"Expected two water meter operands, got {formula!r}")
    # Keep meter 1 (~409..461) first and meter 2 (~226..268.5) second even if sheet swapped them.
    return (parts[1], parts[0]) if parts[0] < parts[1] else (parts[0], parts[1])


def _extract_cleaning_from_sheet(sv: Any, year: int) -> list[tuple[date, str]]:
    by_week: dict[date, str] = {}
    for row in range(1, sv.max_row + 1):
        who_raw = sv.cell(row, 9).value
        mon_val = sv.cell(row, 10).value
        q_val = sv.cell(row, 17).value
        if (
            not isinstance(mon_val, datetime | date)
            or not isinstance(q_val, int | float)
            or str(who_raw or "").endswith(":")
        ):
            continue
        who = str(who_raw or "").replace("\xad", "").strip()
        who = "NIKT" if "NIKT" in who else who
        day = mon_val.date() if isinstance(mon_val, datetime) else mon_val
        if year == 2024:
            week_num = int(q_val)
            # Row 10 is 2024-W01 (labeled 53 by Excel's 2025 grid); row 245 (wk 53) is 2025-W01.
            if week_num == 53:
                if row > 200:
                    continue
                week_num = 1
            monday = date.fromisocalendar(2024, week_num, 1)
        else:
            if day.isocalendar().year != year:
                continue
            monday = day
        by_week[monday] = who
    return sorted(by_week.items())


def _extract_purchases_from_sheet(
    sv: Any, sf: Any, year: int
) -> list[tuple[date, str, Decimal, str]]:
    purchases: list[tuple[date, str, Decimal, str]] = []
    cur_month = 0
    for row in range(8, sv.max_row + 1):
        day_val, who, amt, desc = (sv.cell(row, col).value for col in range(2, 6))
        if isinstance(day_val, str) and day_val.strip() in _MONTH_NUMBERS:
            cur_month = _MONTH_NUMBERS[day_val.strip()]
            continue
        formula = sf.cell(row, 2).value
        if isinstance(formula, str) and formula.startswith("="):
            continue
        if not isinstance(amt, int | float) or not isinstance(who, str) or who.strip() in ("", "-"):
            continue
        clean_desc = str(desc or "").strip()
        low = clean_desc.lower()
        if "saldo z poprzedniego" in low or "wprowadzka" in low:
            continue
        if isinstance(day_val, datetime | date):
            parsed = day_val.date() if isinstance(day_val, datetime) else day_val
            if year == 2024 and parsed.year == 2025:
                parsed = date(2024, parsed.month, parsed.day)
        else:
            parsed = _MISSING_PURCHASE_DATES[(year, cur_month)]
        purchases.append((parsed, who.strip(), Decimal(f"{amt:.2f}"), clean_desc))
    return purchases


def _water_readings(
    sf: Any, row: int, col_before: int, col_after: int
) -> list[tuple[Decimal, Decimal]]:
    b1, b2 = _parse_water_pair(sf.cell(row + 2, col_before).value)
    a1, a2 = _parse_water_pair(sf.cell(row + 2, col_after).value)
    return [(b1, a1), (b2, a2)]


def read_history_sheet(path: Path, year: int) -> YearDataset:
    """Read a historical year from Excel, applying the same cleanups as builtin_dataset."""
    base = builtin_dataset(year)
    wb_val = openpyxl.load_workbook(path, data_only=True)
    wb_frm = openpyxl.load_workbook(path, data_only=False)
    sheet_name = str(year)
    if sheet_name not in wb_val.sheetnames:
        raise CommandError(f"Worksheet {sheet_name!r} not found in {path}")
    sv = wb_val[sheet_name]
    sf = wb_frm[sheet_name]

    extracted_readings: list[dict[str, list[tuple[Decimal, Decimal]]]] = []
    for row in range(1, sv.max_row + 1):
        if sv.cell(row, 9).value != "Prąd G11:":
            continue
        if year == 2024 and sv.cell(row, 11).value is None:
            continue
        block_main: dict[str, list[tuple[Decimal, Decimal]]] = {
            Code.ELECTRICITY: [(_d(sv.cell(row, 11).value), _d(sv.cell(row, 13).value))],
            Code.GAS: [(_d(sv.cell(row + 1, 11).value), _d(sv.cell(row + 1, 13).value))],
            Code.WATER: _water_readings(sf, row, 11, 13),
        }
        if sv.cell(row, 19).value == "Prąd G11:":
            alt_block: dict[str, list[tuple[Decimal, Decimal]]] = {
                Code.ELECTRICITY: [(_d(sv.cell(row, 21).value), _d(sv.cell(row, 23).value))],
                Code.GAS: [(_d(sv.cell(row + 1, 21).value), _d(sv.cell(row + 1, 23).value))],
                Code.WATER: _water_readings(sf, row, 21, 23),
            }
            extracted_readings.append(alt_block)
        extracted_readings.append(block_main)

    # Normalize Nov 2025 Meter 1 typo (456.4 -> 456.1 in Excel) while keeping 1.40 m3 usage.
    months = []
    for spec, readings in zip(base.months, extracted_readings, strict=True):
        if year == 2025 and spec.month == 11:
            readings = {
                **readings,
                Code.WATER: [
                    (Decimal("456.1"), Decimal("456.1")),
                    (Decimal("264.5"), Decimal("265.9")),
                ],
            }
        months.append(
            PeriodSpec(
                month=spec.month,
                reading_date=spec.reading_date,
                note=spec.note,
                readings=readings,
                period_type=spec.period_type,
                date_from=spec.date_from,
                date_to=spec.date_to,
                overrides=spec.overrides,
            )
        )
    return YearDataset(
        year=year,
        tariffs=base.tariffs,
        months=months,
        purchases=_extract_purchases_from_sheet(sv, sf, year),
        weeks=_extract_cleaning_from_sheet(sv, year),
    )


def _resident_email(name: str) -> str:
    slug = name.lower().translate(_ASCII_PL)
    return f"{slug}@flatflow.invalid"


def _ensure_resident(name: str) -> User:
    email = _resident_email(name)
    user = User.objects.filter(email=email).first()
    if user is None:
        user = User.objects.create_user(email=email, display_name=name, preferred_language="pl")
    return user


def _person(owner: User, name: str) -> User:
    if name == "Jacek":
        return owner
    return _ensure_resident(name)


def _resolve_target_owner(option: str | None) -> str:
    if option is None:
        apartments = Apartment.objects.filter(name=APARTMENT).select_related("owner")
        if apartments.count() == 1:
            apt = apartments.first()
            if apt is not None:
                return apt.owner.email
    return _resolve_owner_email("", option)


class Command(BaseCommand):
    help = "Seed historical 2024-2025 utilities, purchases, and cleaning for Na Krzywka."

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--owner-email", type=str, default=None)
        parser.add_argument(
            "--year",
            action="append",
            type=int,
            choices=SUPPORTED_YEARS,
            help="Seed only selected year(s); defaults to both 2024 and 2025.",
        )
        parser.add_argument(
            "--file",
            type=Path,
            default=None,
            help="Optional Excel workbook override; built-in Python data is used by default.",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Wipe test/new changes first and re-seed 2026 + history cleanly.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Required with --reset when DEBUG=False.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["reset"]:
            from apps.utilities.management.commands.reset_seed import reset_and_seed

            reset_and_seed(
                owner_email=options["owner_email"],
                years=options["year"],
                file_path=options["file"],
                force=options["force"],
                stdout=self.stdout,
            )
            return

        with transaction.atomic():
            self._run_additive(options)

    def _run_additive(self, options: dict[str, Any]) -> None:
        years = sorted(set(options["year"] or SUPPORTED_YEARS))
        email = _resolve_target_owner(options["owner_email"])
        owner = User.objects.filter(email=email).first()
        apartment = Apartment.objects.filter(owner=owner, name=APARTMENT).first() if owner else None
        if apartment is None:
            call_command("seed_2026", owner_email=email, stdout=self.stdout)
            owner = User.objects.get(email=email)
            apartment = Apartment.objects.get(owner=owner, name=APARTMENT)
        if owner is None:
            raise CommandError(f"Owner user {email} not found")

        datasets = [
            read_history_sheet(options["file"], year) if options["file"] else builtin_dataset(year)
            for year in years
        ]

        self._ensure_tenancies(apartment, owner, years)
        services = {s.code: s for s in apartment.utility_services.all()}
        meters = {code: list(svc.meters.order_by("id")) for code, svc in services.items()}

        for data in datasets:
            self._ensure_tariffs(services, data.tariffs)
            if not apartment.billing_periods.filter(year=data.year).exists():
                for spec in data.months:
                    self._seed_period(apartment, owner, data.year, spec, services, meters)
            if not apartment.shared_expenses.filter(billing_year=data.year).exists():
                for day, who, amount, what in data.purchases:
                    payer = _person(owner, who)
                    SharedExpense.objects.create(
                        apartment=apartment,
                        paid_by=payer,
                        expense_date=day,
                        billing_year=data.year,
                        amount=amount,
                        description=what,
                        entry_type=SharedExpense.EntryType.PURCHASE,
                        created_by=payer,
                    )
            if not apartment.cleaning_slots.filter(iso_year=data.year).exists():
                self._seed_cleaning(apartment, owner, data.weeks)

        self.stdout.write(
            self.style.SUCCESS(
                f"History {','.join(str(y) for y in years)} ready in {apartment} ({email})."
            )
        )

    def _ensure_tenancies(self, apartment: Apartment, owner: User, years: list[int]) -> None:
        rooms = list(apartment.rooms.order_by("sort_order", "id"))
        today = date(2026, 12, 1)

        # Extend continuous residents (Jacek, Mikołaj) backwards without splitting stays.
        jacek_start = date(2024, 1, 1) if 2024 in years else date(2025, 1, 1)
        mikolaj_start = date(2024, 4, 1) if 2024 in years else date(2025, 1, 1)
        targets = ((owner, jacek_start), (_ensure_resident("Mikołaj"), mikolaj_start))
        for user, target_start in targets:
            stay = apartment.tenancies.filter(user=user).order_by("start_date").first()
            if stay is not None and stay.start_date > target_start:
                stay.start_date = target_start
                apt_services.save_tenancy(stay, today)

        # Pokój 2 historical occupants (vacant periods intentionally have no Tenancy).
        room2 = rooms[1]
        stays: list[tuple[str, date, date]] = []
        if 2024 in years:
            stays.append(("Łukasz", date(2024, 9, 1), date(2024, 11, 18)))
        if 2025 in years:
            stays.extend(
                [
                    ("Współlokator", date(2025, 1, 1), date(2025, 8, 31)),
                    ("Łukasz", date(2025, 9, 1), date(2025, 10, 31)),
                    ("Krzysiek", date(2025, 12, 1), date(2025, 12, 31)),
                ]
            )
        for name, start, end in stays:
            user = _ensure_resident(name)
            if apartment.tenancies.filter(
                user=user, room=room2, start_date=start, end_date=end
            ).exists():
                continue
            apt_services.save_tenancy(
                Tenancy(
                    apartment=apartment,
                    room=room2,
                    user=user,
                    role=Tenancy.Role.TENANT,
                    start_date=start,
                    end_date=end,
                    status=Tenancy.Status.ARCHIVED,
                ),
                today,
            )

    def _ensure_tariffs(
        self, services: dict[str, UtilityService], specs: tuple[TariffSpec, ...]
    ) -> None:
        for spec in specs:
            service = services[spec.code]
            if service.tariffs.filter(is_template=False, valid_from=spec.valid_from).exists():
                continue
            tariff = TariffVersion(
                utility_service=service,
                name=spec.name,
                valid_from=spec.valid_from,
                valid_to=spec.valid_to,
                vat_rate=Decimal(spec.vat),
                conversion_factor=Decimal(spec.conv),
                split_method=SplitMethod.EQUAL,
            )
            components = [
                ComponentIn(
                    name=name,
                    component_type=kind,
                    unit_price_net=Decimal(price),
                    sort_order=idx,
                )
                for idx, (name, kind, price) in enumerate(spec.components)
            ]
            catalog.save_tariff(tariff, components=components)

    def _seed_period(
        self,
        apartment: Apartment,
        owner: User,
        year: int,
        spec: PeriodSpec,
        services: dict[str, UtilityService],
        meters: dict[str, list[Meter]],
    ) -> None:
        period = billing.create_period(
            apartment,
            PeriodIn(
                year=year,
                month=spec.month,
                period_type=spec.period_type,
                date_from=spec.date_from,
                date_to=spec.date_to,
                reading_date=spec.reading_date,
                notes=spec.note,
            ),
        )
        for service in services.values():
            readings = [
                ReadingIn(meter_id=meter.pk, value_before=before, value_after=after)
                for meter, (before, after) in zip(
                    meters[service.code], spec.readings.get(service.code, []), strict=True
                )
            ]
            billing.add_entry(
                period,
                EntryIn(
                    utility_service_id=service.pk,
                    readings=readings,
                    override_cost_gross=spec.overrides.get(service.code),
                ),
            )
        published = datetime.combine(spec.reading_date, time(18, 0), tzinfo=WARSAW)
        billing.publish(period, now=published, notify_tenants=False)
        paid_at = spec.reading_date + timedelta(days=5)
        for share in period.shares.select_related("tenancy__user"):
            billing.add_payment(
                share,
                PaymentIn(
                    amount=share.grand_total,
                    paid_at=paid_at,
                    payment_method=SharePayment.Method.TRANSFER,
                    note="Import historyczny / rozliczono",
                ),
                owner,
                notify_tenant=False,
            )

    def _seed_cleaning(
        self, apartment: Apartment, owner: User, weeks: list[tuple[date, str]]
    ) -> None:
        duty = (
            apartment.cleaning_duties.filter(is_default=True).first()
            or apartment.cleaning_duties.first()
        )
        if duty is None:
            created = [
                CleaningDutyType.objects.create(
                    apartment=apartment,
                    name=name,
                    color_hex=color,
                    is_default=is_default,
                    sort_order=idx,
                )
                for idx, (name, color, is_default) in enumerate(DUTIES)
            ]
            duty = created[0]

        for monday, who in weeks:
            iso = monday.isocalendar()
            start = monday + timedelta(days=apartment.week_shift)
            slot = CleaningScheduleSlot.objects.create(
                apartment=apartment,
                week_start=start,
                week_end=start + timedelta(days=6),
                iso_year=iso.year,
                iso_week=iso.week,
                is_skipped=who == "NIKT",
            )
            if who == "NIKT":
                continue
            person = _person(owner, who)
            assignment = CleaningTaskAssignment.objects.create(
                schedule_slot=slot,
                duty_type=duty,
                status=CleaningTaskAssignment.Status.DONE,
                completed_by=person,
                completed_at=datetime.combine(slot.week_end, time(20, 0), tzinfo=WARSAW),
            )
            assignment.assigned_users.set([person])
