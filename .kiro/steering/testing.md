---
inclusion: auto
name: testing
description: "Running and writing FlatFlow backend tests - skill backend-gate (ruff, format, mypy, pytest with the real exit code, e2e), the pytest test profile (config/test_profile.py instead of backend/.env), PostgreSQL vs the interim SQLite run, fixtures in backend/conftest.py, the 9 mandatory spec tests and which stage owns them, Playwright E2E tests in backend/e2e (marker e2e, live_server). Use before running, writing or changing tests."
---

# Testy backendu

## Uruchamianie

Zawsze skill `backend-gate` (`.kiro/skills/backend-gate/`): podaje wynik każdego kroku i prawdziwy
kod wyjścia, pełny log w `%TEMP%\flatflow-gate.log`. Najpierw testy zmienionej aplikacji
(`-Steps pytest -PytestArgs apps/accounts`), na koniec zadania cała bramka (od Etapu 4 z krokiem
`frontend`: `pnpm check && pnpm build`, od Etapu 5 z krokiem `e2e`; zasady testów frontendu w
`frontend.md`).

## Testy E2E (Playwright, `backend/e2e/`)

- Marker `e2e`: zwykły `pytest` je pomija (`addopts -m 'not e2e'`), krok bramki `e2e` uruchamia
  `pytest -m e2e e2e` po buildzie frontendu (testują `frontend/dist`, nie serwer Vite).
- Serwer startuje fixture `live_server` z pytest-django (wątek w procesie testów, nie
  `manage.py runserver`); pliki statyczne podaje jego `StaticFilesHandler` z `STATICFILES_DIRS`.
  Testy wymagają `django_db(transaction=True)`, bo serwer widzi tylko zatwierdzone dane.
- Logowanie: link z odpowiedzi `request-link/` na stronie (`settings.MAGIC_LINK_IN_RESPONSE = True`,
  `settings.SITE_URL = live_server.url` w fixture `site`).
- `backend/e2e/conftest.py` zdejmuje strażnika `SynchronousOnlyOperation` (sync API Playwrighta
  trzyma pętlę asyncio w wątku testu) tylko w tym katalogu.
- Selektory po rolach i etykietach PL (`get_by_role`, `get_by_label`), jak widzi to użytkownik;
  stan końcowy sprawdzaj też w bazie (statusy, suma udziałów == Brutto, powiadomienia).
- Przeglądarka raz: `.venv\Scripts\python.exe -m playwright install chromium` (cwd `backend`).
- Zrzuty do przeglądu UI: `pytest -m screens e2e` (po `pnpm build`; marker `screens`, nie w
  bramce): każdy widok na desktopie i telefonie, PNG w `%TEMP%\flatflow-screens`
  (`FLATFLOW_SCREENS_DIR`) — czytaj je narzędziem read. Wspólne fixtures `site` i `log_in` w
  `backend/e2e/conftest.py`.
- Zrzuty na stronę publiczną: `pytest -m landing e2e` (po `pnpm build`, nie w bramce): pulpit
  mieszkania z `seed_demo` (desktop, telefon) jako WebP do `frontend/public/landing/`; potem
  jeszcze raz `pnpm build`, żeby trafiły do `dist`.
- `e2e/test_csp.py` (marker `e2e`, w bramce): strony aplikacji, publiczne i admin bez naruszeń CSP;
  próba kontrolna dowodzi, że nasłuch naruszeń działa.

`config/tests/test_frontend.py` łączy obie strony: powłoka SPA pod każdą trasą klienta, aktualny
`frontend/src/api/openapi.json` (po zmianie schematów `manage.py export_openapi` + `pnpm api:types`)
i tłumaczenie każdego kodu `ApiError` w `frontend/src/i18n/{pl,en}.json`.

## Profil testowy

Pod pytest (`PYTEST_VERSION` w środowisku) `config/settings.py` nadpisuje zmienne wartościami z
`config/test_profile.py` (`TEST_ENV`), więc wynik nie zależy od `backend/.env`. Z `.env` lub
środowiska procesu brane są tylko `DB_KEYS` (`DATABASE_URL`, `CONN_MAX_AGE`,
`DB_STATEMENT_TIMEOUT_MS`). `config/tests/test_settings_isolation.py` pilnuje, żeby każdy klucz
`env(...)` z `settings.py` był w `TEST_ENV` albo `DB_KEYS`: nowy klucz w settings = wpis w profilu.

(`DEPLOYMENT_OUTLINE.md` przewidywał plik `backend/.env.pytest`; agent nie może pisać plików
`.env.*` (reguła usera), więc profil jest modułem Pythona — decyzja w `design.md` Etapu 1.)

## Baza

- Docelowo PostgreSQL z `DATABASE_URL` (pytest zakłada bazę `test_<nazwa>`, użytkownik potrzebuje
  `CREATEDB`). To jest jedyny wynik, który zamyka zadanie i etap.
- Dopóki lokalny PostgreSQL nie działa, podgląd na SQLite: skill `backend-gate` z `-Sqlite`
  (ustawia `DATABASE_URL=sqlite:///...` tylko dla tego procesu). W podsumowaniu zawsze napisz, na
  której bazie przeszły testy.

## Pisanie testów

- Układ: `backend/apps/<app>/tests/test_<obszar>.py`, wspólne fixtures w `backend/conftest.py`
  (`owner`, `apartment`, `room`, `make_user`, `api` — klient Django zalogowany przez `force_login`).
- Testuj przez HTTP (`django.test.Client`, ścieżki `/api/...`): uprawnienia, CSRF, sesje i kody
  błędów są częścią kontraktu. Logikę czysto obliczeniową (alokacja, kalkulator) testuj
  bezpośrednio.
- CSRF: zwykły klient go nie wymusza; test CSRF używa `Client(enforce_csrf_checks=True)` i
  ciasteczka z `GET /api/config/`.
- Maile: `django.core.mail.outbox` (pytest-django podstawia backend locmem).
- Czas: daty pobytów w testach stałe (2026), a „dziś” podawaj jawnie argumentem `today` serwisu
  albo przesuwaj pola `created_at` / `expires_at`; nie patchuj zegara globalnie.
- Uprawnienia: dla każdego endpointu przynajmniej owner OK, participant 403 na zapis, obcy 404.

## 9 obowiązkowych testów ze specyfikacji (§9)

| Test | Etap | Plik |
|---|---|---|
| 5 — podmiana lokatora + `access_revoked` | 1 | `apps/apartments/tests/test_handover.py` |
| 1 — regresja 2026 (11 mies., ≤ 0,02 zł) | 2 | `apps/utilities/tests/test_seed_2026.py` |
| 2 — wyprowadzka + najem, 6 — wpłaty częściowe + `due_date` | 2 | `apps/utilities/tests/test_billing.py` |
| 3 — wakat, 4 — opt-out Internetu | 2 | `apps/utilities/tests/test_calculator.py` |
| 7 — kolejka zakupów (wyrównanie + przeniesienie roku) | 3 | `apps/expenses/tests/test_expenses.py` |
| 8 — kalendarz sprzątania, 9 — zamiana + powiadomienia PL/EN | 3 | `apps/cleaning/tests/test_cleaning.py` (Test 9 od Etapu 10 sprawdza regułę usera H4: zamiana od razu w grafiku, odrzucenie cofa) |

Przypomnienia (`send_reminders`) testuj przez `call_command("send_reminders", now="...")`
(`apps/notifications/tests/test_reminders.py`): każdy przebieg z jawnym czasem, idempotencja =
drugi przebieg w tym samym oknie wysyła 0.

Rodzaje mieszkań, współprowadzący (każda część osobno) i osoby bez konta (Etap 13): `apps/apartments/tests/test_kinds.py`
(uprawnienia każdego przełączonego endpointu), `apps/utilities/tests/test_family.py`; śmieci:
`apps/waste/tests/test_waste.py`. Nowy endpoint zapisu dopisz do tabeli w `test_kinds.py`.
Zaproszenia i publiczna rejestracja: `apps/accounts/tests/test_joining.py` (właściciel nie poznaje cudzego konta).
Kod logowania i osobne ciasteczka zainstalowanej aplikacji (Etap 15): koniec `test_magic_link.py`, `e2e/test_login_code.py`.
Logowanie przez Google (Etap 16): `apps/accounts/tests/test_google.py` (`FakeGoogle`) i `e2e/test_google.py`.
Turnstile przy rejestracji: `apps/accounts/tests/test_turnstile.py` (`FakeCloudflare`), `signup.spec.ts`, `e2e/test_turnstile.py`.
Odwiedziny w Umami: `visits.spec.ts` i `e2e/test_visits.py`. Nowy ekran bez logowania (`meta.public`) liczy się sam: nie
wkładaj do jego ścieżki niczego, co dotyczy konkretnej osoby.
Demo (Etap 14): `apps/demo/tests/test_demo.py` i `e2e/test_demo.py`. Funkcję, która wysyła wiadomość, zapisuje plik
albo szuka konta po adresie, dopisz do `test_what_the_demo_cannot_do`.

Kalkulator (`services/calculator.py`) testuj bezpośrednio na dataclassach; przepływy okresów,
udziałów i wpłat przez HTTP (fixture `media` w `test_billing.py`: gaz z licznikiem, śmieci,
Internet, VAT 0 dla prostych liczb).

Nazwa testu zaczyna się od numeru ze specyfikacji (`test_spec5_...`), żeby było widać pokrycie.

## Czego nie robić

- Nie uruchamiaj serwera (`manage.py runserver`; reguła usera go blokuje). Ręczne sprawdzenie w
  przeglądarce robi user.
- Nie oznaczaj zadania jako zrobione na czerwonej albo niepełnej bramce.
