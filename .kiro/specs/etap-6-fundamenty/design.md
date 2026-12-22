# Etap 6 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Rejestracja | `apps/apartments/access.py` `may_create_apartment`, `MeOut.can_create_apartment` | jedna reguła dla API i SPA |
| Dziennik zmian | nowa aplikacja `apps/audit` (`AuditEntry`, `snapshot()`, `diff()`, `record()`, `describe()`), `GET /api/apartments/{id}/audit/?module=&object_id=&action=` | wpisy w tej samej transakcji co zmiana; odczyt dla członków |
| Powiadomienia o akcjach | `apps/notifications/services.py` `members()`, `notify_members()`, zdarzenie `ACTIVITY`; `notify(context=dict \| funkcja języka)` | In-App do mieszkańców z dnia akcji i właściciela, poza autorem |
| Stronicowanie | `apps/core/pagination.py` `newest_first()` (Ninja `CursorPagination`, `-created_at`, `-id`) | powiadomienia i dziennik |
| Frontend | `NotificationBell` (5) + `NotificationItem`, `NotificationsView` (`/notifications`), `LoadMore` (`IntersectionObserver` + przycisk), `lib/usePages.ts`, `AuditPanel` (Zakupy, Serwis, historia wykonań na karcie), potwierdzenia `useConfirm` | |
| Taryfy, okresy | `catalog.save_tariff` → `_repin_drafts`, `billing.create_period(with_entries)`, `billing.missing_utilities`, ostrzeżenie `reading_missing` | `TariffDialog` z `from` („Nowa wersja od…”), `PeriodDialog` z „Dodaj od razu wszystkie aktywne media” |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| G0 | Zakres i tryb (user 2026-12-21): etapy 6–9 z planu „rozbudowa po MVP”; start mimo otwartych zadań 12–14 Etapu 5 (serwer); bez pytań w trakcie, decyzje P w `design.md`, pytania Q na koniec całości; bez czekania na „ok” między etapami | U |
| G1 | Jedna funkcja `may_create_apartment(user)` w `apps/apartments/access.py` (staff, `ALLOW_PUBLIC_SIGNUP` albo już właściciel; w `access.py`, nie w `services.py`, bo `accounts/schemas.py` importuje `access`, a `apartments/services.py` → `apartments/schemas.py` → `accounts/schemas.py` dałby cykl); używa jej `create_apartment` i pole `MeOut.can_create_apartment`. `session.canCreateApartment` czyta to pole, nie powiela reguły | P |
| G2 | Potwierdzenie mają przyciski akcji na kartach („Wykonano dziś”, „Usuń” w Serwisie i Zakupach) z nazwą, datą lub kwotą w treści, a przycisk w trakcie żądania jest zablokowany. „Zapisz” w dialogu nie pyta drugi raz (dialog to już świadoma akcja, a zmiana jest w historii) | P |
| G3 | Stronicowanie Ninja `CursorPagination(ordering=("-created_at", "-id"))`, 20 na stronę, maks. 50, dla powiadomień i dziennika; odpowiedź `{results, next, previous}`, SPA bierze parametr `cursor` z `next` (`nextCursor`). Dzwonek bierze `page_size=5`. Zmiana kontraktu `GET /api/notifications/` (jedyny klient: SPA). Indeks `notif_recipient_newest` `(recipient, -created_at, -id)`. Zły kursor: 422 `validation_error` | P |
| G4 | `AuditEntry`: `apartment` (CASCADE), `actor` (PROTECT), `module` (`EXPENSES` / `MAINTENANCE`; kolejne moduły dojdą migracją choices), `action` (`CREATED` / `UPDATED` / `DELETED` / `DONE`), `object_type`, `object_id`, `object_label` (migawka opisu), `changes` (JSON `{pole: [stare, nowe]}`; Decimal na miejscach pola i daty jako string, liczby całkowite i bool jak w JSON, `null` = brak; `12.5` i `12.50` to nie zmiana; pole puste po obu stronach (`null` / `""`) nie jest zmianą), `created_at`; aktualizacja bez zmian nie zostawia wpisu; indeks `audit_apartment_newest`. Pola osób (`paid_by_id`) zapisane jako id, nazwa rozwiązywana przy odczycie (`people`, jedno zapytanie na stronę, tylko osoby tego mieszkania), więc po usunięciu konta (Etap 7) pokaże się aktualna nazwa. Odczyt: każdy członek (`get_membership`); dziennik obejmuje tylko moduły jawne dla wszystkich (Zakupy, Serwis). Serwis: logika tworzenia, edycji i usuwania przeszła z `api.py` do `services.py`; ręczna zmiana `last_done_date` zeruje `last_notified_at` jak „wykonano”; wykonanie = wpis `DONE` z `done_on` i autorem | P |
| G5 | Zdarzenie `ACTIVITY` (tylko In-App) z `notify_members(apartment, actor, kind, context, *, day, related, action_url, subject)`: odbiorcy to właściciel i osoby z pobytem obejmującym `day` bez odciętego dostępu (`access_revoked=False`), poza autorem i (przy wprowadzce / wyprowadzce) samą osobą. Wywołuje je `audit.record` (Zakupy, Serwis; treść = zmiany w języku odbiorcy, `audit.describe`), a bez wpisu w dzienniku: Sprzątanie (odhaczenie / cofnięcie / pominięcie, rotacja, dodanie i zmiana przypisania, wycofana zamiana) i mieszkańcy (nowy pobyt, archiwizacja, podmiana). Dodanie zakupu zostaje przy `EXPENSE_ADDED` (bez duplikatu), przeniesienie roku = jedno powiadomienie. Dla sprzątania `day` = później z dziś i początku tygodnia dyżuru (nowy lokator słyszy o swoim pierwszym dyżurze). Bez powiadomienia: PATCH przypisania bez zmian, rotacja, która nic nie dodała, ponowne odhaczenie, **wprowadzka z datą w przyszłości** (współlokatorzy nie widzą przyszłych pobytów, `visible_tenancies`; ogłoszenie w dniu wprowadzki wymagałoby timera — odłożone). Powiadomienie powstaje w tej samej transakcji co zmiana (wycofana zmiana = brak powiadomienia; `on_commit` z review odrzucony: testy w transakcji i brak maila, więc nic nie wychodzi na zewnątrz przed commitem). Rozliczenia mediów nie idą do wszystkich (kwoty prywatne) | P |
| G6 | „Nowa wersja od…” tylko na wersji otwartej (`valid_to` puste, nie szablon): `TariffDialog` wypełniony jej składnikami, VAT, przelicznikiem i podziałem, data = 1. dzień miesiąca po późniejszej z dat (dziś, początek źródła), zapis przez `POST /tariffs/` (backend zamyka poprzednią wersję). `save_tariff` nowej wersji (albo po zmianie jej dat) przepina na **nią** pozycje szkiców tego medium, których przypięta datowana taryfa nie obowiązuje w `date_from` pozycji, a nowa obowiązuje; tylko okresy nigdy nieopublikowane (`published_at` puste: ponownie otwarty okres to korekta i zostaje na swoich stawkach), pozycje na szablonie bez zmian. Przepięta pozycja traci wyliczony koszt (`calculated_*` = `null`) do przeliczenia (publikacja przelicza). Klonowanie zostaje (inne mieszkania, szablony) | P |
| G7 | `PeriodIn.with_entries: bool = False` (API zgodne wstecz); dialog nowego okresu wysyła `True` (checkbox domyślnie zaznaczony). Tworzy pozycje aktywnych mediów z datowaną taryfą ważną w `date_from` (bez odczytów: stan „przed” podpowiada się przy edycji jak dotąd). `PeriodOut.missing_utilities`: aktywne media bez pozycji w szkicu (brak ważnej taryfy albo usunięte; w opublikowanych pusta lista). Nowe ostrzeżenie `reading_missing` (medium z licznikiem bez odczytów, `manual_quantity` i ręcznego kosztu). Dialog publikacji wymienia takie media i pyta „Opublikować mimo to?”, bez blokady. `seed_2026` i dotychczasowe testy bez zmian; E2E Grudnia: pozycje są od razu, właściciel edytuje je i wpisuje stany | P |
| G8 | Kanał błędów zapisu w Serwisie i Zakupach: `notify` w środku `atomic`, więc błąd renderowania powiadomienia wycofuje zmianę; w Sprzątaniu i pobytach (poza `atomic`) zmiana zostaje, a klient dostaje 500. Szablony są stałe i pokryte testami (oba języki), więc ryzyko jest małe; ujednolicenie odłożone | P |

## Review końcowe (flatflow-review, 2026-12-21): 7/10, poprawki

Potwierdzone i poprawione:

- Bloker: `members()` brał pobyty z odciętym dostępem (`access_revoked`), więc odcięta osoba z datą końca w przyszłości dostawała `ACTIVITY`. Dodany warunek + test (`test_handover_and_cut_off_people`).
- `_repin_drafts` przepinał na dowolną obowiązującą wersję przy każdej edycji taryfy i w ponownie otwartych okresach; teraz tylko na zapisaną nową (lub przestawioną) wersję, tylko w szkicach nigdy nieopublikowanych, z wyczyszczeniem przestarzałego kosztu (G6, test).
- `SKIPPED` dawał „cofnięte zrobione”: osobny `CLEANING_SKIPPED`.
- Powiadomienia bez zmiany (PATCH przypisania z tymi samymi danymi, rotacja bez nowych dyżurów) wyłączone; dla sprzątania dzień = tydzień dyżuru.
- Wprowadzka z przyszłą datą nie jest ogłaszana (spójnie z `visible_tenancies`).
- Brakujące testy deklarowane w `tasks.md` dopisane: `CLEANING_ASSIGNMENT`, `CLEANING_UNDONE`, `CLEANING_SKIPPED`, `SWAP_CANCELLED`, podmiana lokatora, przeniesienie roku (jedno powiadomienie), wyrównanie startowe.
- Puste pola przy dodaniu i usunięciu nie zaśmiecają dziennika (`diff`); gałąź `else` w szablonach `activity`; `people` czyta tylko `pk, display_name`; stałe `WORDS` na górze modułów; `aria-controls` w `AuditPanel`; „Nowa wersja od…” tylko na wersji otwartej; G7 i tabela architektury zgodne z kodem.

Odrzucone (z powodem):

- `transaction.on_commit` dla `notify_members`: powiadomienie In-App w tej samej transakcji jest wycofywane razem ze zmianą (właściwa semantyka), nic nie wychodzi na zewnątrz; zapisane jako G8.
- Przeniesienie `members()` do `apartments/access.py`: `access.py` ma `User` tylko pod `TYPE_CHECKING`, import w czasie działania groziłby cyklem; reguła („pobyt obejmuje dzień”) jest prosta i pokryta testami.
- Fokus po „Pokaż więcej” (przycisk w stanie ładowania jest wyłączony): drobna dostępność, nowa porcja dochodzi pod przyciskiem, który wraca aktywny; odłożone.
- Em-dash vs en-dash pustej wartości (frontend / backend): kosmetyka.

## Podsumowanie etapu

- Bramka na PostgreSQL 19 (lokalnie, `backend/.env`): ruff 0, format 0, mypy strict 0 (132 pliki), pytest **203 passed**, frontend (vue-tsc, eslint, vitest **44**, `api:check`, build) 0, E2E **1 passed**.
- Nowe: aplikacja `audit`, `apps/core/pagination.py`, zdarzenie `ACTIVITY` (migracje `notifications` 0002, 0003, `audit` 0001), widok `/notifications`, `AuditPanel`, „Nowa wersja od…”, okres z wszystkimi mediami.
- Decyzje P do potwierdzenia: G1–G8.
