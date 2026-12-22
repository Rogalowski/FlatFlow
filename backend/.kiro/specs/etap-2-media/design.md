# Etap 2 — projekt i decyzje

## Modele (`apps/utilities/models.py`)

Pola i precyzje z §4.2: `Meter`, `TariffVersion`, `TariffComponent`, `BillingPeriod`, `UtilityEntry`,
`MeterReading`, `UtilityParticipantShare`, `SharePayment` (+ istniejące `UtilityService`,
`TenancyUtilityExclusion`). Pola JSON (`excluded_services_json`, `media_breakdown_json`) trzymają
kwoty jako stringi (zasada „zero float”).

## Kod

| Plik | Rola |
|---|---|
| `services/calculator.py` | czysty kalkulator na dataclassach (bez ORM): koszt pozycji, wagi, podział LRM, najem |
| `services/billing.py` | okresy, pozycje, odczyty, przeliczenie (ORM ↔ kalkulator), publikacja, reopen, udziały, wpłaty |
| `services/catalog.py` | usługi, liczniki, taryfy, klonowanie |
| `services/exclusions.py` | wykluczenia (Etap 1) |
| `management/commands/seed_2026.py` | seed z arkusza |

## Endpointy (`/api/`)

| Ścieżka | Kto |
|---|---|
| `apartments/{id}/utilities/` (+ `{sid}/`) | GET członek, zapis Owner |
| `apartments/{id}/meters/` (+ `{mid}/`) | GET członek, zapis Owner |
| `apartments/{id}/tariffs/` (+ `{tid}/`, `{tid}/clone/`) | GET członek, zapis Owner |
| `apartments/{id}/billing-periods/` (+ `{pid}/`, `recalculate/`, `publish/`, `reopen/`, `reading-suggestions/`) | GET członek (Participant: tylko opublikowane ze swoim udziałem), zapis Owner |
| `apartments/{id}/billing-periods/{pid}/entries/` (+ `{eid}/`) | Owner |
| `shares/{id}/` (GET, PATCH), `shares/{id}/payments/` (POST), `payments/{id}/` (DELETE) | GET Owner + właściciel udziału, zapis Owner |

Nowe kody błędów: `tariff_missing`, `tariff_overlap`, `tariff_in_use`, `utility_in_use`,
`meter_in_use`, `meter_not_of_service`, `entry_exists`, `period_not_draft`, `period_not_published`,
`no_entries`, `no_participants`, `room_weights_not_one`, `share_has_payments`, `invalid_reading`,
`negative_total`. Ostrzeżenia pozycji (bez blokady): `reading_gap`, `tariff_not_valid`.

## Decyzje i założenia

Status: **U** uzgodnione z userem, **P** do potwierdzenia, **Q** pytanie.

| # | Decyzja | Status |
|---|---|---|
| M1 | Okres seedu = miesiąc kalendarzowy (1. – ostatni dzień). Arkusz spisuje liczniki 2. dnia kolejnego miesiąca (kolumny „Od/Do” 02→02) — te odczyty należą do okresu miesiąca, a `reading_date` = data „Do” (marzec: 27.03 z nagłówka „liczniki spisane”). Tylko tak daty pobytów ze specyfikacji (30.09 / 01.10, 31.10 / 01.11) dają podział z tabeli referencyjnej. Sprawdzone symulacją: wszystkie 11 miesięcy (suma + 3 osoby) różnią się od tabeli o ≤ 0,01 zł. Potwierdzone przez usera 2026-12-19 | U |
| M2 | Zaokrąglenie: Brutto pozycji (medium) do 0,01 zł (ROUND_HALF_UP), potem Largest Remainder tej kwoty między osoby; `media_total` = suma po mediach, więc suma udziałów == suma Brutto okresu | P |
| M3 | Dni: `date_to` włącznie; `days_count = date_to − date_from + 1`; `days_present` = część wspólna z pobytem; `days_in_month` = długość miesiąca (`year`, `month`) okresu | P |
| M4 | Wagi podziału: `EQUAL` i `PER_PERSON` — osobodni; `BY_ROOM_WEIGHT` — dzień po dniu waga zajętego pokoju dzieli się równo między osoby mieszkające w nim tego dnia (para: Etap 1, D15 a), pusty dzień nie waży nic, normalizacja przenosi resztę na pozostałych (wakat). Po review 2026-12-19: pierwsza wersja (`max(dni okresu, suma dni)`) liczyła źle parę wyprowadzającą się w trakcie okresu | P |
| M5 | Składnik `PER_PERSON` (śmieci): ilość = Σ dni osób / `days_in_month` (osobomiesiące). Dla pełnego miesiąca = liczba osób (spec: „cena × N”); w podokresach nie nalicza podwójnie | P |
| M6 | Opt-out w części okresu: dni wykluczenia odejmują się od dni osoby dla tego medium | P |
| M7 | Metoda `CUSTOM` ze specyfikacji nie ma definicji — nie jest oferowana | P |
| M8 | Taryfa pozycji: z wejścia albo automatycznie: nieszablonowa taryfa medium ważna w `date_from` okresu (najpóźniejsze `valid_from`); brak → 400 `tariff_missing`. Nowa taryfa po bezterminowej zamyka ją (`valid_to` = dzień przed); nakładanie → 409. Taryfa użyta w opublikowanym okresie ma zamrożone ceny, daty początku i VAT (409 `tariff_in_use`, klonuj); nazwę i `valid_to` wolno zmienić. Pozycja z taryfą nieważną w dacie okresu dostaje ostrzeżenie `tariff_not_valid` (bez blokady) | P |
| M9 | Klonowanie: do medium tego samego lub innego mieszkania tego samego właściciela; kopiuje składniki; body: `valid_from`, `valid_to`, `name`, `utility_service_id`, `is_template` (domyślnie `false`: klon szablonu jest zwykłą taryfą) | P |
| M10 | Pozycje: daty z okresu (synchronizowane przy przeliczeniu); jedna pozycja na medium w okresie (409 `entry_exists`); `manual_quantity` zastępuje sumę liczników, `override_cost_gross` zastępuje wyliczenie; brak `value_before` → ostatni `value_after` licznika z wcześniejszego okresu; różnica → ostrzeżenie `reading_gap` w odpowiedzi (bez blokady); `reading-suggestions/` zwraca podpowiedzi dla aktywnych liczników | P |
| M11 | Statusy: `DRAFT` → `publish` → `PUBLISHED` → `reopen` → `DRAFT`. `CLOSED` zarezerwowany (bez endpointu w specyfikacji). Edycja tylko w `DRAFT`; dodawanie i usuwanie wpłat tylko w opublikowanym. Daty okresu muszą leżeć w jego miesiącu (`invalid_dates`); etykieta automatyczna podąża za datami | P |
| M12 | Publikacja: przelicza okres; wymaga pozycji i sumy wag aktywnych pokoi = 1,0000 (D18, 400 `room_weights_not_one`); `due_date` z body (ustawia go wszystkim udziałom) albo data publikacji + `default_payment_due_days`; ponowna publikacja po reopen bez `due_date` w body zachowuje termin okresu i terminy przesunięte ręcznie w udziałach. Powiadomienie o publikacji — Etap 3 | P |
| M13 | Przeliczenie zachowuje korekty ręczne, wpłaty, tytuły przelewu i terminy udziałów; udział z wpłatami nie może zniknąć (409 `share_has_payments`). Po reopen przeliczenie bierze **bieżące** pobyty, wagi pokoi, czynsze i wykluczenia (nie zapisane snapshoty): korekta starego okresu po zmianie wag w pokojach zmieni jego udziały. Potwierdzone przez usera 2026-12-19 | U |
| M14 | Status wpłat: `PAID` gdy wpłacono ≥ suma (także suma 0,00), `PARTIAL` gdy 0 < wpłacono < suma, `UNPAID` gdy 0. Nadpłata dozwolona, `remaining = max(0, …)`, `settled_at` przy przejściu na `PAID`. Suma udziału nie może być ujemna (400 `negative_total`). Edycja wpłaty = usunięcie + nowa (API ze specyfikacji) | P |
| M15 | Korekta ręczna (może być ujemna) tylko w `DRAFT`; `due_date` i tytuł przelewu edytowalne zawsze | P |
| M16 | Participant: lista okresów `PUBLISHED`/`CLOSED` z jego udziałem; widzi koszty mediów okresu i tylko swój udział (czynsz innych jest prywatny, Etap 1 D19) | P |
| M17 | Tytuł przelewu z `transfer_title_template` (`{name}`, `{label}`); pusty szablon → `Media {label} - {name}` | P |
| M18 | Seed: właściciel z `--owner-email`, domyślnie e-mail z komórki B4 arkusza (Jacek); lokatorzy dostają adresy `<imię>@flatflow.invalid` (domena zarezerwowana, poczta nie wychodzi; zmiana w adminie; ok usera 2026-12-19). Idempotencja: mieszkanie „Na Krzywka” tego właściciela już jest → nic się nie dzieje; całość (z kontem właściciela) w jednej transakcji. Grudzień z arkusza jest pomijany, powtórzony miesiąc, obca formuła licznika albo zły wiersz → `CommandError` | P |
| M19 | Seed: nazwy składników taryf (paliwo, dystrybucja, abonament, opłata mocowa…) przyjęte z typowych rachunków — do poprawienia w danych | P |
| M20 | Seed: publikacja w dniu odczytu (12:00), `due_date` +7, każdy udział opłacony jedną wpłatą `TRANSFER` w dniu publikacji | P |
| M21 | openpyxl zwraca liczby z komórek jako float: seed zamienia je przez `Decimal(str(v))` (najkrótszy zapis = tekst z pliku) i kwantyzuje do 0,001; formuły wodomierzy (`=461+268.5`) czyta jako tekst | P |
| M22 | Krzysiek i Janek (grafik), zakupy, sprzątanie, serwis z §9 — seed rozszerza Etap 3 | P |
| M23 | Usunięcie usługi, licznika, taryfy tylko nieużywanych (409 `*_in_use`), inaczej dezaktywacja | P |
| M24 | Test 2 nie ma kwot w specyfikacji: test sprawdza wzory (czynsz proporcjonalny, skalowanie stałych, ciągłość licznika A → B) | P |
| M25 | Admin: udziały i wpłaty tylko do podglądu (zapisy idą przez API, które przelicza saldo); mieszkanie z okresami rozliczeniowymi nie da się usunąć (409) | P |
| M26 | Arkusz `NaKrzywka_Wydatki_Sprzątanko.xlsx` jest potrzebny Testowi 1, ale zawiera e-mail właściciela (B4) i dane lokatorów: user docelowo usunie go z repozytorium (2026-12-19). Wtedy Test 1 i seed nie mają danych: przed usunięciem trzeba przenieść odczyty (same liczby, bez e-maili) do pliku danych testowych — zadanie na moment usuwania | U |

### Review 2026-12-19 (`flatflow-review`, 7/10)

Poprawione: wagi pokoju dla par i nakładających się pobytów (M4), termin udziału nadpisywany przy
przeliczeniu (M12, M13), daty okresu poza miesiącem (M11), ostrzeżenie o nieważnej taryfie (M8),
edycja daty końca zamrożonej taryfy (M8), klon szablonu (M9), brak blokady w `update_share`,
usuwanie wpłat w szkicu (M11), ujemna suma udziału (M14), lista okresów bez N+1 (adnotacja sumy),
admin wpłat (M25), błąd 500 przy usuwaniu mieszkania z okresami (M25), odporność seeda (M18),
`type: ignore` w teście, nowe testy (para w części okresu, nakładanie pobytów, termin udziału,
`share_has_payments`, PATCH udziału przez lokatora).
Odrzucone z powodem: pętle `setattr` w endpointach PATCH (ten sam wzorzec co Etap 1, logiki w nich
nie ma); `Result.gross` (koszt naliczony z korektą per medium, czytają go testy kalkulatora — jedno
pole bez kosztu utrzymania); N+1 w `warnings` (kilka zapytań na okres, do poprawy w Etapie 4, jeśli
UI będzie tego wymagać).
Decyzje usera (2026-12-19): M1, M13 tak, M18 i M19 ok, M26 — arkusz docelowo poza repo.
