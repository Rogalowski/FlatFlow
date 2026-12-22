# Etap 2 — Silnik mediów, Wpłaty, Podokresy i Seed 2026: wymagania

Źródło: `docs/FlatFlow_Specyfikacja.md` §1 (reguły), §4.2 (modele), §5 (wzory, taryfy 2026), §7
(endpointy Media i Płatności), §9 (seed, tabela referencyjna, Testy 1–4 i 6), §10 (Etap 2 i DoD).

DoD ze specyfikacji: seed 2026 ładuje Sty–Lis 2026 (z 2 wodomierzami i luką marzec→kwiecień);
Testy 1–4 oraz Test 6 przechodzą na zielono.

## R1. Media, liczniki, taryfy (§4.2, §7 Media)

- R1.1 CRUD usług `/api/apartments/{id}/utilities/` (Owner; podgląd dla członków): kod, nazwa,
  jednostka, licznikowa, `allow_opt_out` (Internet domyślnie tak), kolejność, aktywność.
- R1.2 Liczniki `/api/apartments/{id}/meters/`: wiele na medium (2 wodomierze), wymiana licznika =
  dezaktywacja starego (`replaced_at`) + nowy (`installed_at`).
- R1.3 Taryfy `/api/apartments/{id}/tariffs/` z dowolną liczbą składników netto
  (`VARIABLE_UNIT`, `FIXED_MONTHLY_PRORATED`, `FIXED_MONTHLY_FLAT`, `PER_PERSON`), VAT, przelicznik,
  metoda podziału (`EQUAL`, `BY_ROOM_WEIGHT`, `PER_PERSON`), zakres ważności, `is_template`.
- R1.4 `/tariffs/{id}/clone/`: kopia na przyszłe miesiące lub do innego mieszkania tego samego
  właściciela, bez ruszania historii.
- R1.5 Participant widzi stawki (pełna transparentność), nie zmienia ich.

## R2. Okresy rozliczeniowe i odczyty (§1, §4.2 `BillingPeriod`, `UtilityEntry`, `MeterReading`)

- R2.1 CRUD `/api/apartments/{id}/billing-periods/`: okres pełny lub podokres (wyprowadzka), bez
  `unique(apartment, year, month)`, `reading_date`, `include_rent` (domyślnie `False`), etykieta, notatki.
- R2.2 Pozycje okresu (jedno medium z przypiętą taryfą) z odczytami liczników lub ilością ręczną
  i opcjonalną ręczną korektą kosztu brutto.
- R2.3 `value_before` podpowiada się z ostatniego odczytu licznika, ale zawsze jest edytowalne;
  różnica daje miękkie ostrzeżenie (bez blokady, np. luka marzec → kwiecień 2026).
- R2.4 `/recalculate/`, `/publish/` (`due_date` = publikacja + `default_payment_due_days`,
  edytowalny), `/reopen/` (korekta opublikowanego okresu).
- R2.5 Participant widzi opublikowane okresy ze swojego pobytu i swój udział.

## R3. Kalkulator (§5, `apps/utilities/services/calculator.py`)

- R3.1 Koszt medium: zużycie z liczników (suma po licznikach) lub ilość ręczna; Netto = składniki
  zmienne × zużycie × przelicznik + stałe proporcjonalne do dni + stałe + osobowe; Brutto = Netto × (1 + VAT).
- R3.2 Wakat: koszty tylko na aktywne pobyty; wagi `BY_ROOM_WEIGHT` normalizowane do 1,0000
  (`effective_weight_snapshot`); opłaty osobowe skalują się do liczby osób.
- R3.3 Opt-out: wykluczony płaci 0,00 zł za medium, reszta dzieli koszt.
- R3.4 Largest Remainder: suma udziałów == Brutto co do grosza.
- R3.5 Najem przy `include_rent`: `BY_MONTH_DAYS` lub `ANNUAL_DAILY_RATE`;
  `grand_total = media + najem + korekta ręczna`.
- R3.6 Decyzja usera (Etap 1, D18): publikacja zablokowana, gdy suma wag aktywnych pokoi ≠ 1,0000.

## R4. Udziały i wpłaty (§4.2 `UtilityParticipantShare`, `SharePayment`, §5 pkt 4, §7 Płatności)

- R4.1 Zamrożony udział na lokatora: dni obecności, wagi, rozbicie mediów, najem, korekta, suma,
  termin, wpłacono, pozostało, status `UNPAID` / `PARTIAL` / `PAID`, tytuł przelewu.
- R4.2 `POST /api/shares/{id}/payments/`, `DELETE /api/payments/{id}/`: atomowe przeliczenie
  `amount_paid`, `remaining_amount = max(0, suma − wpłacono)`, statusu.
- R4.3 `PATCH /api/shares/{id}/`: korekta ręczna, termin, tytuł przelewu (Owner).
- R4.4 Zaległe udziały (po `due_date`, status ≠ `PAID`) — selektor dla przypomnień; sama wysyłka
  przypomnień (cron `send_reminders`) jest w Etapie 3.

## R5. Seed 2026 (§9)

- R5.1 `manage.py seed_2026 --file <xlsx>`, idempotentny: mieszkanie „Na Krzywka” (MODERN_TOWER,
  Owner Jacek jako `OWNER_RESIDENT`), 3 pokoje (0,4418 / 0,2971 / 0,2611), rotacja Kamil →
  Przemek (30.09 / 01.10), Mikołaj → Remik (31.10 / 01.11).
- R5.2 5 mediów, taryfy 2026 z tabeli §5 (prąd v1/v2, woda v1/v2), 2 wodomierze z formuł arkusza,
  luka marzec → kwiecień, `reading_date` (marzec 27.03), notatki.
- R5.3 11 okresów Sty–Lis (bez Grudnia), `PUBLISHED`, `include_rent=False`, udziały opłacone.
- R5.4 Zakupy, sprzątanie i serwis z §9 dochodzą do seedu w Etapie 3 (ich modele powstają tam).

## R6. Testy obowiązkowe

- Test 1 — regresja 2026: 11 miesięcy, tolerancja ≤ 0,02 zł, suma udziałów == Brutto.
- Test 2 — wyprowadzka w połowie miesiąca + indywidualny najem (podokresy 15 + 15 dni).
- Test 3 — wakat: wagi 0,4418 i 0,2611 → 62,85 % / 37,15 %, śmieci × 2, 0 zł dla zewnętrznego właściciela.
- Test 4 — opt-out z Internetu: 0,00 zł i 2 × 30,00 zł.
- Test 6 — wpłaty częściowe: `due_date` +7 dni, 200 z 459,89 → `PARTIAL` / 259,89, druga wpłata → `PAID`,
  przypomnienia tylko dla `UNPAID` / `PARTIAL` po terminie.
