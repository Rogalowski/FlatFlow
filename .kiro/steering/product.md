---
inclusion: always
---

# Produkt: Mieszkownik (nazwa kodowa FlatFlow)

Mieszkownik to dwujęzyczna (PL/EN), darmowa aplikacja webowa do rozliczania mediów i najmu, wspólnych
zakupów domowych, kalendarza sprzątania, serwisu i wywozu śmieci w jednym lub wielu mieszkaniach. Jest
dla rodzin, współlokatorów i wynajmujących: przy tworzeniu mieszkania wybiera się jego rodzaj i
potrzebne części (Etap 13). Bez KSeF, faktur i płatności online; utrzymanie wspiera dobrowolna wpłata
(`DONATE_URL`). Zastępuje arkusz `NaKrzywka_Wydatki_Sprzątanko.xlsx`. Multi-tenant od dnia 1: jednostką izolacji jest `Apartment`.
Rejestracja na serwerze jest publiczna od 23.12.2026 (`ALLOW_PUBLIC_SIGNUP=True`; domyślnie wyłączona).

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
   `/api/auth/request-link/`. Kod z tego samego maila (Etap 15): 8 cyfr, 15 min, 5 prób, tylko na
   stronie, która o niego poprosiła. Google (Etap 16): dowód adresu na równi z linkiem, tylko gdy Google
   za adres ręczy; od Google zapisujemy tylko adres. Rejestracja e-mailem z kluczami w `.env` wymaga
   tokenu Cloudflare Turnstile (`apps/accounts/turnstile.py`), a bez odpowiedzi Cloudflare odmawia.
5. **Kontrakt API:** wyłącznie Django Ninja (nie DRF). Od Etapu 4 po każdej zmianie schematów
   regeneruj typy TS (`openapi-typescript`).
6. **PL/EN:** żadnych polskich stringów zahardkodowanych w komponentach Vue (`vue-i18n`). Maile,
   powiadomienia i PDF w `User.preferred_language`. Błędy API niosą stabilny `code`, który
   tłumaczy frontend.
7. **UI: tylko tokeny z `frontend/src/styles/main.css`, jasny i ciemny motyw** (decyzje usera, Etap 13
   D13–D14, zamiast zielonej palety i Light Mode ze specyfikacji): Canvas `#FBF4F3`, Surface `#FFFFFF`,
   Line `#ECDFE0`, Brand `#3B0F1C`, Accent `#8D3060`, Tint `#F9EAF0`, Ink `#2B0B15`, Muted `#705860`,
   OK `#1C7047`, Warn `#8C550B`, Alert `#C02719`; liczby w tabelach `tabular-nums`.

## Niezmienniki domenowe

- Publiczne demo (Etap 14, `ALLOW_DEMO`): gość bez e-maila dostaje na 24 h własną kopię trzech przykładowych
  mieszkań. Demo niczego nie wysyła, nie przyjmuje plików i nie łączy się z prawdziwymi kontami.
- Rodzaj mieszkania (`Apartment.kind`, Etap 13): `FAMILY` — same koszty domu (bez udziałów, czynszu,
  terminów i wpłat, pokoje ukryte, zakupy bez kolejki); `SHARED` — rozliczenie jak w wynajmie, prowadzi
  jeden z mieszkańców; `RENTAL` — domyślny i dla mieszkań sprzed Etapu 13. `Apartment.modules`: co
  najmniej jedna część; wyłączona znika z menu i pulpitu i nie wysyła przypomnień, dane zostają.
- Współprowadzący (`Tenancy.manages`: lista części, tylko `FAMILY` i `SHARED`): edytuje zaznaczone części
  (media z taryfami, zakupy, sprzątanie, serwis, śmieci), w pozostałych może tyle, co każdy. Osoby, numer konta, rodzaj, części, usunięcie i przekazanie: tylko Owner.
- Osoba bez konta (`User.has_account=False`, tylko `FAMILY`): samo imię, bez logowania i wiadomości; po
  dopisaniu e-maila dostaje zaproszenie. Zaproszony (`invited_email`) dołącza dopiero po otwarciu
  linku; do tego czasu Owner widzi tylko to, co sam wpisał. Nazwisko i telefon wymagane tylko od lokatora w `RENTAL`.
- Dwie odrębne listy finansowe: Media/Najem (edytuje Owner albo współprowadzący mediów, Participant ma
  podgląd) i Wspólne zakupy (`SharedExpense`, dodają wszyscy aktywni) nigdy nie mieszają się w jednym saldzie.
- Owner może mieć `Tenancy` z rolą `OWNER_RESIDENT` (wlicza się do mediów, zakupów, sprzątania)
  albo zarządzać lokalem z zewnątrz (bez `Tenancy`, zero kosztów).
- Lokatorów nigdy się nie usuwa: koniec pobytu = `end_date` + `status=ARCHIVED`.
  `access_revoked=True` (tylko na zarchiwizowanym pobycie) daje 403 do tego mieszkania, a gdy
  użytkownik nie ma innego dostępu i publiczna rejestracja jest wyłączona, blokuje Magic Link
  i kończy jego sesje (przy włączonej może założyć własne: E14 Etapu 14). „Usuń z mieszkania”
  (Etap 10, H8) to koniec pobytu + odcięcie w jednym kroku; historia i rozliczenia zostają.
- Pusty pokój nie obciąża właściciela: media dzielą się tylko między aktywne pobyty; wagi
  `BY_ROOM_WEIGHT` aktywnych pokoi normalizuje się do 1,0000 (`effective_weight_snapshot`).
- Opt-out (`TenancyUtilityExclusion`, np. Internet): wykluczony płaci 0,00 zł, reszta dzieli koszt.
- `BillingPeriod` nie ma `unique(apartment, year, month)` (podokresy). `MeterReading.value_before`
  podpowiada się, ale zawsze jest edytowalne (miękkie ostrzeżenie przy luce, np. marzec → kwiecień).
- `include_rent` domyślnie `False`; publikacja ustawia `due_date = +7 dni`; wpłaty częściowe
  `UNPAID → PARTIAL → PAID`. Zmiana konta, odbiorcy i BLIK-a: kod z maila właściciela i powiadomienie
  dla płacących (`apps/apartments/payments.py`, G16 w `etap-16`). Bez kodu QR (Etap 13 D7, zamiast QR ZBP ze specyfikacji): numer konta,
  odbiorca, tytuł i BLIK z „Kopiuj”.
- Zakupy: `JOIN_EQUALIZATION` przy wprowadzce, `YEAR_ROLLOVER` na nowy rok (od 1 stycznia ręcznie, 6 stycznia
  sam; 1 stycznia przypomnienie o brakujących zakupach, G21 w `etap-16`).
- Wywóz śmieci (`WastePickup`): gotowe daty, nie reguła; dodawanie „co N tygodni”, własne daty albo
  plik `.ics` czytany w przeglądarce. Przypomnienie od 18:00 dnia poprzedniego, raz na osobę i dzień,
  do mieszkańców z kontem.
- Sprzątanie tygodniowe, od dnia `Apartment.week_starts_on` (domyślnie poniedziałek; zmiana przesuwa cały
  grafik); `assigned_date=None` = cały tydzień. Zamiana (decyzja usera,
  Etap 10 H4, zamiast „dopiero akceptacja podmienia” ze specyfikacji) ustawia się w grafiku od
  razu, adresat potwierdza albo odrzuca (In-App + Email); odrzucenie lub wycofanie przywraca
  poprzedni stan. Mieszkaniec sam rezerwuje dyżur; właściciel nadpisuje bez pytania albo prosi o
  przejęcie z uwagą.
