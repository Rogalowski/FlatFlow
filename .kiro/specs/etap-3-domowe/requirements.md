# Etap 3 — Zakupy, Sprzątanie, Powiadomienia, PDF/QR, Wykresy: wymagania

Źródło: `docs/FlatFlow_Specyfikacja.md` §1, §3 (role), §4.3 (modele), §5 (kolejka zakupów), §6
(powiadomienia), §7 (endpointy), §9 (seed: zakupy, sprzątanie, serwis; Testy 7–9), §10 (Etap 3).

DoD ze specyfikacji: Testy 7–9 przechodzą, działa pełna macierz powiadomień PL/EN, generuje się PDF
z poprawnym QR ZBP oraz dane do wykresów.

## R1. Wspólne zakupy (`SharedExpense`, §4.3, §5)

- R1.1 CRUD `/api/apartments/{id}/expenses/`: zakupy dodają wszyscy aktywni mieszkańcy; Participant
  edytuje i usuwa własne, Owner wszystkie. Odrębna lista — nigdy nie łączy się z mediami.
- R1.2 `/summary/`: bilans roku (`billing_year`) każdego aktywnego mieszkańca i kolejka (najniższa suma).
- R1.3 `/equalize-join/`: wpis `JOIN_EQUALIZATION` na najniższe saldo pozostałych (nowy lokator).
- R1.4 `/rollover-year/`: różnice (saldo − min) jako `YEAR_ROLLOVER` w roku N+1.

## R2. Kalendarz sprzątania (§4.3)

- R2.1 Katalog obowiązków `/cleaning-duties/` (Owner; podgląd dla członków).
- R2.2 Tygodnie pon–nd `/cleaning-slots/` (opcja NIKT = `is_skipped`), przypisania całotygodniowe
  (`assigned_date=None`) i dzienne, 1 lub wiele osób; generator rotacji `/generate-rotation/`.
- R2.3 `PATCH /api/cleaning-assignments/{id}/status/`: osoba przypisana (lub Owner) odhacza DONE.
- R2.4 Zamiany `POST /api/cleaning-swaps/` + `/respond/`: wymagają zgody drugiej osoby (In-App + Email);
  dopiero akceptacja podmienia przypisanie.

## R3. Serwis (`MaintenanceItem`)

- R3.1 CRUD `/maintenance/` (Owner) + `/mark-done/`; podgląd dla członków z terminem i stanem.

## R4. Powiadomienia (§6)

- R4.1 Model `Notification`, `GET /api/notifications/`, `POST /api/notifications/mark-read/`, licznik
  nieprzeczytanych w `/api/auth/me/`.
- R4.2 Macierz zdarzeń §6 (In-App / Email) w `preferred_language` odbiorcy.
- R4.3 `manage.py send_reminders`: zaległe wpłaty, sprzątanie (niedziela 18:00, 08:00 w dniu zadania),
  alerty serwisowe (7 dni przed i po terminie, max co 14 dni) — idempotentnie (timer co 15–30 min).

## R5. PDF i QR ZBP, analityka

- R5.1 `GET /api/shares/{id}/payment-qr/`: kod QR ZBP na `remaining_amount`.
- R5.2 `GET /api/shares/{id}/export-pdf/`: rachunek PDF (PL/EN) z datą spisu, rozbiciem i QR.
- R5.3 `GET /api/apartments/{id}/analytics/utilities/`: koszty i zużycie fizyczne per medium i miesiąc.

## R6. Seed (§9) i testy

- R6.1 `seed_2026` dopisuje: 4 zakupy (106,00 zł), obowiązek „Całe mieszkanie” + tygodnie 1–48
  (NIKT → `is_skipped`), strefy Kuchnia / Łazienka / Korytarz / Śmieci, Krzysiek i Janek jako
  historyczni uczestnicy, 4 pozycje serwisowe — także do bazy już zasilonej w Etapie 2.
- R6.2 Test 7 — kolejka zakupów (wyrównanie + przeniesienie roku); Test 8 — kalendarz (tydzień + dni +
  wiele osób, uprawnienia); Test 9 — zamiana + powiadomienie i e-mail w języku odbiorcy, podmiana
  dopiero po akceptacji.
