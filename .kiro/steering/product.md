---
inclusion: always
---

# Produkt: Kwaternik (nazwa kodowa FlatFlow)

Kwaternik to dwujęzyczna (PL/EN) aplikacja webowa do rozliczania mediów i najmu, wspólnych zakupów
domowych, kalendarza sprzątania i serwisu w jednym lub wielu mieszkaniach. Zastępuje arkusz
`NaKrzywka_Wydatki_Sprzątanko.xlsx`. Multi-tenant od dnia 1: jednostką izolacji jest `Apartment`.
Start w trybie prywatnym (`ALLOW_PUBLIC_SIGNUP=False`).

Użytkownik (Jacek) jest jedynym developerem i właścicielem produktu, a w danych startowych także
właścicielem-mieszkańcem (`OWNER_RESIDENT`) mieszkania „Na Krzywka”.

## Źródła wymagań

| Plik | Rola |
|---|---|
| `FlatFlow_Specyfikacja_Final.docx` (v3.1, 18.12.2026) | źródło prawdy: modele, API, UI, powiadomienia, 9 testów, etapy. Czytaj kopię `docs/FlatFlow_Specyfikacja.md` (generowana skillem `spec-sync`, nie edytuj ręcznie) |
| `.kiro/specs/etap-N-*/` | wymagania, projekt i zadania etapu wyprowadzone ze specyfikacji, z uzgodnionymi decyzjami (`workflow.md`) |
| `claude.md` | streszczenie specyfikacji dla innych asystentów (twarde zasady i niezmienniki poniżej) |
| `DEPLOYMENT_OUTLINE.md` | wstępny zarys deploymentu i skryptów (wzorzec Imponderium), otwarte decyzje w §3 i §6 |
| `NaKrzywka_Wydatki_Sprzątanko.xlsx` | dane do `seed_2026` i regresji (Sty–Lis 2026, bez Grudnia) |

- Specyfikacja i `claude.md` nazywają arkusz `NaKrzywka_Wydatki_Sprzątanko (1).xlsx`; na dysku jest
  bez „ (1)”. `scripts/setup_dev.sh` przyjmuje obie nazwy.
- Gdy źródła się różnią, wygrywa decyzja uzgodniona z userem (status U w `design.md` etapu), potem
  specyfikacja. Inną rozbieżność zgłoś, nie rozstrzygaj jej po cichu.
- Hook SessionStart mówi, gdy `docs/FlatFlow_Specyfikacja.md` nie odpowiada plikowi `.docx`:
  wtedy najpierw skill `spec-sync`.

## Twarde zasady (NON-NEGOTIABLE)

1. **Zero `float`** w kwotach, stawkach, wagach, metrażach i licznikach: `DecimalField`
   (PostgreSQL `NUMERIC`) i `decimal.Decimal`; w JSON-ie Decimal wychodzi jako string.
2. **Grosze:** podział kwoty między osoby metodą Largest Remainder (`apps/core/allocation.py`),
   suma udziałów == Brutto co do 0,01 zł.
3. **Izolacja `Apartment`:** każdy endpoint sprawdza członkostwo i rolę (`Owner` / `Participant`)
   przez `apps/apartments/access.py`. Brak IDOR: obiekt z cudzego mieszkania = 404.
4. **Sekrety i auth:** nigdy nie commituj `.env`, kluczy, haseł. Tokeny Magic Link tylko jako
   SHA-256, jednorazowe, TTL 15 min (login) / 24 h (zaproszenie), rate limit na
   `/api/auth/request-link/`.
5. **Kontrakt API:** wyłącznie Django Ninja (nie DRF). Od Etapu 4 po każdej zmianie schematów
   regeneruj typy TS (`openapi-typescript`).
6. **PL/EN:** żadnych polskich stringów zahardkodowanych w komponentach Vue (`vue-i18n`). Maile,
   powiadomienia i PDF w `User.preferred_language`. Błędy API niosą stabilny `code`, który
   tłumaczy frontend.
7. **UI tylko Light Mode (Biophilic Modern):** Canvas `#F7F9F8`, Surface `#FFFFFF`, Border
   `#E2E8E5`, Primary Forest `#1B4332`, Botanical Sage `#2D6A4F`, Leaf Tint `#E8F3EE`, Charcoal Ink
   `#111815`, Architectural Gray `#5C6B64`, Amber `#D97706`, Red `#DC2626`; liczby w tabelach
   `tabular-nums`.

## Niezmienniki domenowe

- Dwie odrębne listy finansowe: Media/Najem (edytuje tylko Owner, Participant ma podgląd) i
  Wspólne zakupy (`SharedExpense`, dodają wszyscy aktywni) nigdy nie mieszają się w jednym saldzie.
- Owner może mieć `Tenancy` z rolą `OWNER_RESIDENT` (wlicza się do mediów, zakupów, sprzątania)
  albo zarządzać lokalem z zewnątrz (bez `Tenancy`, zero kosztów).
- Lokatorów nigdy się nie usuwa: koniec pobytu = `end_date` + `status=ARCHIVED`.
  `access_revoked=True` (tylko na zarchiwizowanym pobycie) daje 403 do tego mieszkania, a gdy
  użytkownik nie ma innego dostępu, blokuje Magic Link i kończy jego sesje. „Usuń z mieszkania”
  (Etap 10, H8) to koniec pobytu + odcięcie w jednym kroku; historia i rozliczenia zostają.
- Pusty pokój nie obciąża właściciela: media dzielą się tylko między aktywne pobyty; wagi
  `BY_ROOM_WEIGHT` aktywnych pokoi normalizuje się do 1,0000 (`effective_weight_snapshot`).
- Opt-out (`TenancyUtilityExclusion`, np. Internet): wykluczony płaci 0,00 zł, reszta dzieli koszt.
- `BillingPeriod` nie ma `unique(apartment, year, month)` (podokresy). `MeterReading.value_before`
  podpowiada się, ale zawsze jest edytowalne (miękkie ostrzeżenie przy luce, np. marzec → kwiecień).
- `include_rent` domyślnie `False`; publikacja ustawia `due_date = +7 dni`; wpłaty częściowe
  `UNPAID → PARTIAL → PAID`; QR ZBP na `remaining_amount`.
- Zakupy: `JOIN_EQUALIZATION` przy wprowadzce, `YEAR_ROLLOVER` na nowy rok.
- Sprzątanie tygodniowe (pon–nd); `assigned_date=None` = cały tydzień. Zamiana (decyzja usera,
  Etap 10 H4, zamiast „dopiero akceptacja podmienia” ze specyfikacji) ustawia się w grafiku od
  razu, adresat potwierdza albo odrzuca (In-App + Email); odrzucenie lub wycofanie przywraca
  poprzedni stan. Mieszkaniec sam rezerwuje dyżur; właściciel nadpisuje bez pytania albo prosi o
  przejęcie z uwagą.
