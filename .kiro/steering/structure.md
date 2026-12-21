---
inclusion: always
---

# Struktura repozytorium (monorepo)

| Ścieżka | Zawartość |
|---|---|
| `backend/` | projekt Django; `manage.py`, `pyproject.toml` (ruff, mypy, pytest, bandit), `requirements*.txt` |
| `backend/config/` | settings (też `DJANGO_VITE`, WhiteNoise, HTTPS za proxy), `urls.py` (API, admin, `media/` (okładki), powłoka SPA pod każdą inną ścieżką), `views.py` (`spa`, `media`), `templates/index.html`, `templates/ops/` (mail `backup_alert`), `api.py` (instancja `NinjaAPI`, routery, handler `ApiError`), `checks.py` (kontrole `check --deploy`, rejestruje je `apps.py`), `test_profile.py` (profil env pod pytest), komendy `runserver` (port 40088), `export_openapi` (schemat dla frontendu), `backup_alert` (mail do superuserów, gdy kopia bazy padnie) i `smoke_live` (kontrole działającej usługi po deployu) |
| `backend/apps/core/` | kod bez modeli wspólny dla aplikacji: `errors.py` (`ApiError`), `allocation.py` (Largest Remainder), `schemas.py` (typy Decimal, `PatchSchema`) |
| `backend/apps/accounts/` | `User` (bez hasła), `MagicLoginToken`, `LinkRequest` (rate limit), auth API, maile PL/EN |
| `backend/apps/apartments/` | `Apartment`, `Room`, `Tenancy`; `access.py` (członkostwo i role); API mieszkań, pokoi, pobytów |
| `backend/apps/utilities/` | media: `UtilityService`, `TenancyUtilityExclusion`, liczniki, taryfy, okresy, pozycje, odczyty, udziały, wpłaty; `services/` (`calculator.py` — czysty kalkulator, `billing.py` (też powiadomienia o rachunkach i przypomnienia o wpłatach), `catalog.py`, `exclusions.py`, `payment_qr.py` — QR ZBP, `bill_pdf.py` — PDF rachunku w ReportLab, czcionki DejaVu w `apps/utilities/fonts/`); komenda `seed_2026` (media, zakupy, sprzątanie, serwis) |
| `backend/apps/notifications/` | `Notification`; `services.py` (`notify()` — In-App + e-mail z szablonów `templates/notifications/<zdarzenie>.<pl\|en>.txt`, `Reminders`); API dzwonka; komenda `send_reminders` |
| `backend/apps/expenses/` | `SharedExpense`: wspólne zakupy, bilans roku, kolejka, wyrównanie startowe, przeniesienie roku |
| `backend/apps/cleaning/` | `CleaningDutyType`, `CleaningScheduleSlot`, `CleaningTaskAssignment`, `CleaningSwapRequest`: tygodnie pon–nd, rotacja, statusy, zamiany, przypomnienia |
| `backend/apps/maintenance/` | `MaintenanceItem`: terminy serwisowe, stan, alerty |
| `backend/scripts/` | `init_dev_env.py` (szablon konfiguracji: tworzy `backend/.env` i `backend/.env.example` — uruchamia user; nowy klucz `env(...)` w settings = wpis w jego `TEMPLATE`), serwerowe: `backup_db.sh`, `restore_check.sh`, `db_env.py` |
| `backend/e2e/` | testy przeglądarkowe Playwright (`live_server`, fixtures w `conftest.py`): `test_december_2026.py` — Grudzień 2026 przez UI (marker `e2e`, test akceptacyjny Etapu 5), `test_screens.py` — zrzuty widoków do przeglądu UI (marker `screens`) |
| `frontend/` | SPA Vue 3 + TypeScript (Vite, port dev 40089): `package.json` (pnpm, skrypty `dev`, `build`, `check`, `api:types`), `src/` — układ w `frontend.md` |
| `scripts/` | Git Bash: `setup_dev.sh`, `predeploy_check.sh`, `audit.sh`, `runtime_versions.sh` |
| `deploy.sh` | deploy na VPS (Etap 5) |
| `docs/FlatFlow_Specyfikacja.md` | kopia specyfikacji `.docx` (skill `spec-sync`) |
| `.kiro/` | steering, specs etapów, skills, agent review, hook |

Nowa aplikacja: `backend/apps/<nazwa>/`, `label` = nazwa katalogu.

## API

Jedna instancja `NinjaAPI` pod `/api/` (OpenAPI: `/api/openapi.json`, docs `/api/docs` tylko z
`DEBUG`). Domyślne uwierzytelnienie: sesja Django (`django_auth`, sprawdza CSRF dla metod
modyfikujących). Endpointy publiczne mają `auth=None` i same wymuszają CSRF.

| Prefiks | Router |
|---|---|
| `/api/config/` | publiczna konfiguracja dla SPA + ciasteczko CSRF |
| `/api/auth/` | `request-link/`, `verify-token/`, `signup/`, `me/`, `logout/` |
| `/api/apartments/` | mieszkania, `cover/`, `{id}/rooms/`, `{id}/tenancies/` (+ `archive/`, `replace/`, `invite/`, `revoke-access/`) |
| `/api/apartments/{id}/` (router `utilities`, pełne ścieżki) | `utilities/`, `meters/`, `tariffs/` (+ `clone/`), `billing-periods/` (+ `entries/`, `reading-suggestions/`, `recalculate/`, `publish/`, `reopen/`), `analytics/utilities/` |
| `/api/shares/{id}/` (+ `payments/`, `payment-qr/`, `export-pdf/`), `/api/payments/{id}/` | udziały, wpłaty, QR ZBP (SVG), PDF rachunku (`lang=pl\|en`) |
| `/api/tenancies/{id}/exclusions/` | wykluczenia z mediów |
| `/api/apartments/{id}/expenses/` (router `expenses`) | zakupy, `summary/`, `equalize-join/`, `rollover-year/` |
| `/api/apartments/{id}/` (router `cleaning`) | `cleaning-duties/`, `cleaning-slots/` (+ `generate-rotation/`, `{id}/assignments/`), `cleaning-assignments/{id}/` |
| `/api/cleaning-assignments/{id}/status/`, `/api/cleaning-swaps/` (+ `respond/`, `cancel/`) | odhaczanie i zamiany (członkostwo sprawdzane po obiekcie) |
| `/api/apartments/{id}/maintenance/` (router `maintenance`) | pozycje serwisowe, `{id}/mark-done/` |
| `/api/notifications/` | lista (`unread_only`), `mark-read/` |

## Mapa steeringu (`.kiro/steering/`)

- Zawsze: `product.md`, `tech.md`, `structure.md`, `code-style.md`, `research-first.md`, `git.md`,
  `workflow.md`.
- `inclusion: auto` (wczytaj `load_resource`, gdy temat dotyczy): `testing.md` przed uruchamianiem
  lub pisaniem testów, `subagents.md` przed delegowaniem, `frontend.md` przy kodzie w `frontend/`.
- `inclusion: manual` (czytaj narzędziem read): `kiro-config.md` przed zmianą czegokolwiek w
  `.kiro/` albo w uprawnieniach.
