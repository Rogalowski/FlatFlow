# Etap 3 — projekt i decyzje

## Aplikacje

| App | Modele | Kod |
|---|---|---|
| `notifications` | `Notification` | `services.notify()` (In-App + opcjonalny e-mail z szablonów PL/EN), API listy i oznaczania; komenda `send_reminders` (zbiera przypomnienia wszystkich aplikacji) |
| `expenses` | `SharedExpense` | bilanse, kolejka, wyrównanie, przeniesienie roku |
| `cleaning` | `CleaningDutyType`, `CleaningScheduleSlot`, `CleaningTaskAssignment`, `CleaningSwapRequest` | kalendarz, rotacja, statusy, zamiany |
| `maintenance` | `MaintenanceItem` | terminy, stan, alerty |
| `utilities` (dalej) | — | QR ZBP (`services/payment_qr.py`), PDF rachunku (`services/bill_pdf.py`, czcionki `fonts/`), analityka, powiadomienia przy publikacji i wpłacie |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| # | Decyzja | Status |
|---|---|---|
| N1 | PDF: ReportLab 5.1 (czysty Python) zamiast WeasyPrint ze specyfikacji, który wymaga Pango/HarfBuzz (brak na Windowsie dev, na VPS instaluje root). Czcionka DejaVu Sans (TTF z polskimi znakami) w `apps/utilities/fonts/` z licencją, wyjęta z koła `matplotlib` z PyPI; ReportLab osadza tylko użyte znaki (ok. 50 kB na PDF). Uzgodnione 19.12.2026 | U |
| N2 | Powiadomienie zapisuje `title` i `body` wyrenderowane w języku odbiorcy w chwili zdarzenia (specyfikacja: „title_pl, title_en lub renderowane w preferred_language”) + `event_type`, `action_url`, `related_object_type/id`. Szablony `notifications/<zdarzenie>.<pl\|en>.txt` (1. linia = tytuł) | P |
| N3 | E-mail z powiadomienia: błąd SMTP jest logowany, powiadomienie In-App zostaje (`email_sent=False`) | P |
| N4 | Mieszkańcy (zakupy, sprzątanie): osoby z pobytem obejmującym dany dzień. Owner bez pobytu (zarządca) nie jest w kolejce zakupów ani grafiku, ale może dodawać i poprawiać wszystkie wpisy | P |
| N5 | Kolejka: najniższa suma roku wśród mieszkańców aktywnych w dniu odniesienia (dziś przycięte do roku); remis → kolejność pobytów (od najstarszego) | P |
| N6 | Wyrównanie startowe: kwota = minimum sum **pozostałych** mieszkańców (przykład spec: Jacek 150, Przemek 120 → 120), raz na osobę i rok (409, w bazie częściowy unikat `one_join_equalization_per_year`); data = start pobytu lub dziś | P |
| N7 | Przeniesienie roku N → N+1: mieszkańcy aktywni 31.12.N; wpisy `YEAR_ROLLOVER` z datą 1.01.N+1 tylko dla nadwyżek > 0; drugi raz → 409. Dozwolone od 1.01.N+1 (wcześniej 400 `year_not_over`; do 26.12.2026 było od 1.12.N), a od 6.01 zamyka timer (G21 w `etap-16`); zakupy roku N dopisane po przeniesieniu nie przechodzą już do N+1 | U |
| N8 | Zakup Participanta: `paid_by` = on sam; Owner może wskazać dowolnego mieszkańca. `ADJUSTMENT` (może być ujemna), `JOIN_EQUALIZATION`, `YEAR_ROLLOVER` tylko Owner/systemowo. Nowy zakup → powiadomienie In-App dla pozostałych mieszkańców, z informacją o kolejce | P |
| N9 | Tydzień sprzątania: `week_start` musi być poniedziałkiem, jeden slot na tydzień (409). Przypisanie dzienne musi leżeć w tygodniu; przypisane osoby muszą mieszkać w lokalu w tym tygodniu; slot NIKT nie ma przypisań | P |
| N10 | Generator rotacji: od `week_start` przez `weeks` tygodni, `people_per_week` osób na tydzień z listy `user_ids` (domyślnie mieszkańcy tych tygodni w kolejności pobytów), cyklicznie. Każdy tydzień bierze kolejne osoby z listy, które mieszkają w lokalu w tym tygodniu (wyprowadzka / wprowadzka w trakcie). Tydzień NIKT i tydzień, który już ma ten obowiązek na cały tydzień, zostają bez zmian i nie zużywają kolejki (następna osoba sprząta w kolejnym tygodniu) | P |
| N11 | Status zadania: osoba przypisana lub Owner; `DONE` zapisuje `completed_by/at`, powrót na `PENDING` je czyści | P |
| N12 | Zamiana: inicjator musi być przypisany do zadania źródłowego; cel — mieszkaniec; opcjonalnie zadanie celu (wymiana dwustronna, cel musi być do niego przypisany). Akceptacja: w zadaniu źródłowym inicjator → cel, w zadaniu celu cel → inicjator; jedna oczekująca prośba na zadanie (409 `swap_pending`, w bazie częściowy unikat `one_pending_swap_per_duty`). Odrzucona / zaakceptowana nie zmienia się już. Inicjator może wycofać oczekującą prośbę: `POST /api/cleaning-swaps/{id}/cancel/` → `CANCELLED` (endpoint spoza specyfikacji, bez niego błędna prośba blokowałaby zadanie). Gdy przypisania zmieniły się od prośby, akceptacja nie zmienia kalendarza: prośba przechodzi w `CANCELLED`, odpowiedź 409 `swap_stale` | P |
| N13 | Serwis: `next_due_date = last_done_date + interval_days`; stan `OK` / `DUE_SOON` (≤ 7 dni) / `OVERDUE` / `NO_SCHEDULE`. `mark-done` może zrobić każdy członek (spec: lokator oznacza wymianę filtra), data nie z przyszłości (400 `invalid_dates`), zeruje `last_notified_at` | P |
| N14 | Alert serwisowy: od 7 dni przed terminem, ponownie najwcześniej po 14 dniach, do wykonania; od 08:00; odbiorcy: Owner + mieszkańcy; e-mail gdy `notify_email_enabled`. `last_notified_at` zapisany przed wysyłką: przerwany przebieg nie powtórzy alertu tym samym osobom | P |
| N15 | Przypomnienie o zaległej wpłacie: pierwszy dzień po `due_date` od 08:00, potem co 7 dni, dopóki nie `PAID` (spec: „cron codzienny” — codzienny mail byłby spamem) | P |
| N16 | Sprzątanie: niedziela ≥ 18:00 — plan na tydzień od jutra dla osób z przypisaniami; dzień zadania ≥ 08:00 — przypisania dzienne; raz na (zadanie, osoba, termin) — śladem są zapisane powiadomienia | P |
| N17 | Publikacja okresu: powiadomienie (In-App + Email) dla lokatorów z udziałami, przy ponownej publikacji jako korekta; parametr `notify` (domyślnie tak). Owner-mieszkaniec nie dostaje powiadomienia o rachunku, który sam opublikował. Nowa taryfa (pierwszy opublikowany okres z nią) → In-App dla lokatorów. Wpłata → In-App dla lokatora | P |
| N18 | QR ZBP (z pamięci, do sprawdzenia aplikacją banku; sprawdzenie odroczone przez usera 19.12.2026): `NIP\|PL\|NRB(26 cyfr)\|kwota w groszach (6 cyfr)\|odbiorca (≤20)\|tytuł (≤32)\|\|\|`, kodowanie UTF-8, poziom korekcji M, domyślny margines; odpowiedź SVG, ten sam kod w PDF. Wymaga polskiego IBAN mieszkania; `remaining_amount` = 0 lub > 9999,99 zł → 409 (w PDF: brak kodu). QR udziału widzi lokator tego udziału i Owner; współlokator dostaje 404 | Q |
| N19 | Analityka: opublikowane okresy, suma po podokresach w miesiącu; per medium: koszt (z korektą) i zużycie fizyczne (`calculated_usage`, w jednostce medium); parametr `years` (domyślnie wszystkie) | P |
| N20 | Seed Etapu 3 działa także na bazie zasilonej w Etapie 2: każda sekcja (zakupy, sprzątanie, serwis) dodaje się, gdy jej jeszcze nie ma. Tygodnie z arkusza deduplikowane po poniedziałku, tylko 2026-W01…W48 (spec). Serwis z §9 (link filtra: brak w arkuszu — puste) | P |
| N21 | Adresy w domenie zastrzeżonej `.invalid` (lokatorzy z seeda) dostają tylko powiadomienie In-App, bez próby wysyłki maila | P |
| N22 | Decyzja o zamianie (`SWAP_DECIDED`): inicjator In-App + Email; Owner, gdy nie jest stroną zamiany, tylko In-App | P |
| N23 | `send_reminders` (w aplikacji `notifications`, w Etapie 5 uruchamiany timerem `systemd --user`; częstotliwość dowolna, bo przypomnienia są idempotentne): przypomnienia dzienne od 08:00 (`REMINDER_HOUR`), każda pozycja osobno — błąd jednej jest logowany i nie zatrzymuje pozostałych, a na końcu komenda kończy się `CommandError` (kod ≠ 0 widoczny w `systemd`). SMTP z limitem czasu `EMAIL_TIMEOUT` (domyślnie 20 s) | P |
| N24 | Seed przenosi grafik sprzątania z arkusza bez sprawdzania pobytów (np. Kamil występuje w grafiku po wyprowadzce, tak jak w arkuszu); walidacja mieszkańców obowiązuje w API | P |
| N25 | PDF rachunku `GET /api/shares/{id}/export-pdf/` (`services/bill_pdf.py`): uprawnienia jak `GET /api/shares/{id}/` (Owner każdy udział, także szkic z ostrzeżeniem „PROJEKT”; lokator tylko swój opublikowany; reszta 404). Język: parametr `lang=pl\|en`, domyślnie `preferred_language` pobierającego (Owner może pobrać rachunek w języku lokatora). Strona 1: dane okresu i data spisu, media (taryfa, zużycie, koszt mieszkania z dopiskiem „ustalony ręcznie” przy `override_cost_gross`, udział, „wyłączone”), suma (media / najem / korekta tylko gdy są), płatność (konto, odbiorca, tytuł, kwota pozostała, BLIK, QR) albo „Opłacone w całości”; dalej odczyty liczników i składniki taryf (ceny netto, przelicznik `× k` przy cenie zmiennej, gdy k ≠ 1, VAT). Szkic nie ma kodu QR (kwota niefinalna). Tytuł „…mediów i najmu”, gdy `include_rent`. Kwoty z separatorem tysięcy. Zużycie „—” dla mediów bez licznika i ilości. Nazwa pliku `flatflow-RRRR-MM-<id>.pdf`, `attachment` | P |

## Review Etapu 3 (flatflow-review, 7/10)

Poprawione:

- Zamiana zaakceptowana po zmianie przypisań psuła kalendarz → blokada wiersza, ponowne sprawdzenie,
  `CANCELLED` + 409 `swap_stale` (N12); endpoint `cancel/` dla inicjatora.
- Rotacja liczyła mieszkańców raz dla całego zakresu → mieszkańcy liczeni co tydzień, wskaźnik
  kolejki przesuwa się tylko w tygodniach z przypisaniem (N10).
- Wyścigi: częściowe unikaty `one_join_equalization_per_year` i `one_pending_swap_per_duty`.
- Owner-mieszkaniec dostawał powiadomienie o własnym rachunku (N17); maile do `.invalid` (N21).
- `send_reminders`: izolacja błędów per pozycja i kod wyjścia, start od 08:00, `last_notified_at`
  serwisu zapisany przed wysyłką, `EMAIL_TIMEOUT` (N14, N15, N23).
- QR: kodowanie UTF-8 i domyślny margines (N18); `mark-done` bez dat z przyszłości (N13);
  przeniesienie roku od 1 stycznia następnego roku (N7); kolejność przypisań `nulls_first` (najpierw całotygodniowe);
  parametr `year` ograniczony typem `Year`.

Odrzucone:

- Zastąpienie pętli `setattr` w aktualizacjach jawnymi polami: schematy `PatchSchema` już ograniczają
  pola, pętla jest tym samym wzorcem co w Etapach 1–2.
- Trasy `action_url` (`/apartments/{id}/cleaning` itd.) bez odpowiednika w SPA: router frontendu
  powstaje w Etapie 4 i dostosuje się do tych ścieżek albo je zmieni razem z szablonami.

## Review PDF rachunku (flatflow-review, 7/10)

Poprawione:

- Cena zmienna gazu bez przelicznika (0,239 zł / m3 zamiast 0,239 zł × 11,533 / m3) → przelicznik
  przy cenie, test z k ≠ 1.
- Szkic z działającym QR → szkic bez kodu; koszt ręczny oznaczony; „1 dzień”; tytuł z najmem;
  separator tysięcy; zaokrąglanie w `_number` zamiast obcinania przez `number_format`; nieznany
  język sprowadzany do `pl` także dla formatu liczb; szerokość tabeli płatności liczona z komórki;
  stałe style wyrównane do prawej zamiast zagnieżdżonego warunku.
- Testy: najem i korekta w sumie, mieszkanie bez konta (bez QR), `?lang=en` dla Ownera z PL, 403 po
  `access_revoked`.

Odrzucone / przesunięte:

- Dwa dodatkowe zapytania (`apartment.owner`, `tenancy.room`) na jeden PDF: recenzent sam uznał je
  za pomijalne.
- Typ `application/pdf` w OpenAPI (`openapi_extra`): przy generowaniu typów TS w Etapie 4, razem z
  `payment-qr/` (SVG).
