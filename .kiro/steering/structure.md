---
inclusion: always
---

# Struktura repozytorium (monorepo)

| Ścieżka | Zawartość |
|---|---|
| `backend/` | projekt Django; `manage.py`, `pyproject.toml` (ruff, mypy, pytest, bandit), `requirements*.txt` |
| `backend/config/` | settings (też `DJANGO_VITE`, WhiteNoise, HTTPS za proxy, `SECURE_CSP` z nonce), `urls.py` (API, admin (`/admin/login/` → `/login`), `media/` (okładki), strony publiczne, powłoka SPA pod każdą inną ścieżką poza `/en/…`), `views.py` (`spa` z `noindex`, `media`), `public.py` (strony publiczne bez JS aplikacji: `/` dla gościa (zalogowany dostaje SPA), `/en/`, `/prywatnosc`, `/en/privacy`; `robots.txt`, `sitemap.xml`, `/favicon.ico`, `/.well-known/ai-security-notice` (`AI_NOTICE`: zakaz pentestów dla agentów AI); `PAGES`, `META`, dane strukturalne JSON-LD strony głównej, `GOOGLE_SITE_VERIFICATION`), `middleware.py` (`Permissions-Policy`, limit wielkości i liczby zapytań, przekierowanie z `www.`), `wsgi.py` (proces strony nie uruchamia programów: `subprocess` w kodzie strony działałby lokalnie, a na serwerze kończył się `PermissionError`; wolno go używać tylko komendom `manage.py`), `templates/index.html`, `templates/public/` (`base`, `icon.html` (ikony Lucide jako inline SVG, `name`, `size`), `contact_link.html` (`mailto:` na `CONTACT_EMAIL`), `home.pl\|en` (strona „portfolio”), `privacy.pl\|en` — szkic polityki prywatności), `templates/ops/` (mail `backup_alert`), `api.py` (instancja `NinjaAPI`, routery, handler `ApiError`), `checks.py` (kontrole `check --deploy`: E001–E009, W001, W002 — zdalna baza bez `sslmode=require`; rejestruje je `apps.py`), `test_profile.py` (profil env pod pytest), komendy `runserver` (port 40088), `export_openapi` (schemat dla frontendu), `backup_alert` (mail do superuserów, gdy kopia bazy padnie), `watch_log` (strażnik logów: mail przy błędach, ataku i śladach włamania, raport dzienny; stan serwera w `server_state.py`, wspólna wysyłka w `ops_mail.py`) i `smoke_live` (kontrole działającej usługi po deployu, też strona publiczna `/`) |
| `backend/apps/core/` | kod bez modeli wspólny dla aplikacji: `errors.py` (`ApiError`), `allocation.py` (Largest Remainder), `schemas.py` (typy Decimal, `PatchSchema`), `pagination.py` (`newest_first()`: strony kursorowe `{results, next, previous}`), `crypto.py` (MultiFernet z `FIELD_ENCRYPTION_KEYS`: `encrypt`, `decrypt`, `available`), `pdf.py` (klocki PDF rachunku i raportów: czcionki DejaVu z `apps/core/fonts/`, style, `p`, `grid`, `pairs`, `totals`, `footer`, `document`, `money`, `number`, `day`) |
| `backend/apps/accounts/` | `User` (bez hasła; `last_name`, `phone` E.164, `has_account` — osoba dodana samym imieniem nie ma konta, `invited_email` — zaproszony, który jeszcze nie dołączył, `removed_at`), `MagicLoginToken` (`LOGIN`, `INVITE`, `DELETE`; link i kod z tego samego maila), `LinkRequest` (rate limit), `InvitationSent` (limit dzienny), auth API, maile PL/EN; `naming.py` (`person_name` — imię z dopiskiem „usunięty użytkownik”), `joining.py` (przyjęcie zaproszenia: nowe konto albo połączenie z istniejącym), `deletion.py` (przeszkody, link potwierdzający, anonimizacja konta), `google.py` (logowanie przez Google: OpenID Connect z PKCE przez `urllib`), `turnstile.py` (Cloudflare Turnstile w formularzu rejestracji), `contact.py` (wiadomość z formularza „Kontakt” na `CONTACT_EMAIL`); komenda `prune_auth` (timer przypomnień: prośby o link po oknie limitu, tokeny dobę po wygaśnięciu lub użyciu, konta bez logowania po 7 dniach) |
| `backend/apps/apartments/` | `Apartment` (`kind`: `FAMILY` / `SHARED` / `RENTAL`, `modules`: włączone części, `residents_see`: co mieszkańcy widzą z rozliczeń innych, `week_starts_on`: pierwszy dzień tygodnia grafiku), `Room`, `Tenancy` (`manages`: części, które osoba współprowadzi), `OwnershipTransfer` (przekazanie mieszkania, akceptuje odbiorca); `access.py` (członkostwo i role: `require_owner` — ustawienia, `require_manager` / `can_manage` z częścią (`ApartmentModule`) — media, grafik, serwis, zakupy, śmieci; `may_create_apartment`); API mieszkań, pokoi, pobytów, przekazań |
| `backend/apps/utilities/` | media: `UtilityService`, `TenancyUtilityExclusion`, liczniki, taryfy, okresy, pozycje, odczyty, udziały, wpłaty; `services/` (`calculator.py` — czysty kalkulator, `billing.py` (też powiadomienia o rachunkach i przypomnienia o wpłatach), `catalog.py`, `exclusions.py`, `bill_pdf.py` — PDF rachunku w ReportLab na klockach `apps/core/pdf.py`); komenda `seed_2026` (media, zakupy, sprzątanie, serwis), `seed_demo` (fikcyjne mieszkanie „Słoneczna 12” do zrzutów strony publicznej, `@demo.invalid`), `seed_dev` (tylko `DEBUG=True`: po jednym mieszkaniu każdego rodzaju do testowania, `@dev.invalid`; `--reset`, `--remove`; nie dotyka „Na Krzywka”) |
| `backend/apps/notifications/` | `Notification`, `NotificationSettings` (kategorie × kanały e-mail / Telegram / WhatsApp, czat Telegrama, zaszyfrowane dane CallMeBot), `NotificationDelivery` (kolejka Telegram / WhatsApp z ponowieniami 1 / 5 / 30 min); `services.py` (`notify()` — In-App + e-mail z szablonów `templates/notifications/<zdarzenie>.<pl\|en>.txt`, kontekst jako słownik albo funkcja języka, ważne zdarzenia do kolejki; `notify_members()` — `ACTIVITY` do członków poza autorem; `deliver_due`, `read_telegram`; `Reminders`); `telegram.py`, `whatsapp.py` (klienci na `urllib`, błąd = `DeliveryError(code, permanent)`); API dzwonka (strony kursorowe) i kanałów; komendy `send_reminders`, `deliver_notifications` (timer co minutę) |
| `backend/apps/audit/` | `AuditEntry`: dziennik zmian mieszkania (Zakupy, Serwis); `services.py` (`snapshot`, `diff`, `record` — zapis w transakcji zmiany + `ACTIVITY`, `describe` — zmiany PL/EN); API `GET /api/apartments/{id}/audit/` |
| `backend/apps/expenses/` | `SharedExpense`: wspólne zakupy, bilans roku, kolejka, wyrównanie startowe, przeniesienie roku |
| `backend/apps/cleaning/` | `CleaningDutyType`, `CleaningScheduleSlot`, `CleaningTaskAssignment` (`booked_by`: rezerwacja mieszkańca), `CleaningSwapRequest` (`from_user`, `applied_at`: zamiana od razu w grafiku, odrzucenie cofa): tygodnie od wybranego dnia (`week_of`, `set_week_start`), rotacja, statusy, rezerwacje, zamiany i prośby właściciela, przypomnienia; `end_swaps_of` (koniec zamian osoby, która odchodzi) |
| `backend/apps/maintenance/` | `MaintenanceItem`: terminy serwisowe, stan, alerty |
| `backend/apps/demo/` | publiczne demo (Etap 14, `ALLOW_DEMO`): `DemoCopy`, `sample.py` (trzy mieszkania PL / EN, wspólne z `seed_dev`), `services.py` (`start`, `spend`, `end`, `prune`, limity), komenda `prune_demo`; blokady: `refuse_demo` w `accounts/services.py`, licznik zmian w `accounts/auth.py` |
| `backend/apps/waste/` | `WastePickup` (frakcja, własna nazwa, data): wywóz śmieci; `services.py` (dodanie wielu dat, przesunięcie, wyczyszczenie przyszłych, `upcoming()` dla pulpitu, `remind()` — przypomnienie od 18:00 dnia poprzedniego) |
| `backend/apps/usage/` | `UsageEvent` (odsłony tras i kliknięcia nazwane kluczem i18n, bez treści; 180 dni): zapis z przeglądarki, zestawienie dla superusera (`services.stats`), komenda `prune_usage` (timer przypomnień) |
| `backend/apps/reports/` | bez modeli (nie w `INSTALLED_APPS`), czyta pozostałe aplikacje, nikt jej nie importuje: `services.py` + `report_pdf.py` (raport PDF miesiąca / roku: media, zakupy), `dashboard.py` (pulpit mieszkania, lista mieszkań przełącznika, `dues()`), `schemas.py`, `api.py` |
| `backend/scripts/` | `init_dev_env.py` (szablon konfiguracji: tworzy `backend/.env` i `backend/.env.example` — uruchamia user; nowy klucz `env(...)` w settings = wpis w jego `TEMPLATE`), `brand_images.py` (ikony, obraz OG i `site.webmanifest` do `frontend/public/`), `room_photos.py` (zdjęcia wnętrz z Pixabay do `frontend/public/rooms/`: tabela `PHOTOS` z id, autorem i kadrem, wymaga `PIXABAY_API_KEY`; pliki są w repo), serwerowe: `backup_db.sh`, `restore_check.sh`, `db_env.py` |
| `backend/e2e/` | testy przeglądarkowe Playwright (`live_server`, fixtures w `conftest.py`): `test_december_2026.py` — Grudzień 2026 przez UI (marker `e2e`, test akceptacyjny Etapu 5), `test_family_home.py` — Rodzina od zera: dziecko bez e-maila, rachunek bez udziałów, terminy śmieci na pulpicie (marker `e2e`), `test_csp.py` — żadna strona nie łamie CSP (marker `e2e`), `test_screens.py` — zrzuty widoków do przeglądu UI (marker `screens`), `test_landing_shots.py` — zrzuty pulpitu `seed_demo` do `frontend/public/landing/` (marker `landing`) |
| `frontend/` | SPA Vue 3 + TypeScript (Vite, port dev 40089): `package.json` (pnpm, skrypty `dev`, `build`, `check`, `api:types`), `src/` — układ w `frontend.md`; `public/` (kopiowane do `dist/` → `/static/`: favicony, `og-image.jpg`, `site.webmanifest`, `landing/*.webp`, `rooms/*.webp`) |
| `scripts/` | Git Bash: `setup_dev.sh`, `predeploy_check.sh`, `audit.sh` (pip-audit, `pnpm audit`, bandit, gitleaks), `runtime_versions.sh` |
| `scripts/git-hooks/pre-commit` | hook grafu kodu: przebudowa graphify i `git add` grafu przy commicie z kodem (`GRAPHIFY.md`) |
| `graphify-out/` | graf wiedzy o kodzie; w gicie `graph.json` i nazwy społeczności, zakres w `.graphifyignore` |
| `.claude/` | hooki Claude Code dla graphify (`settings.json`, `hooks/`) |
| `deploy.sh` | deploy na VPS (Etap 5); `./deploy.sh prod --restart` = sam restart po zmianie `.env` |
| `docs/FlatFlow_Specyfikacja.md` | kopia specyfikacji `.docx` (skill `spec-sync`) |
| `docs/SECURITY_AUDIT.md` | przegląd OWASP ASVS 5.0 L2 i Top 10 2025: stan, dowody `plik:linia`, uwagi S1–S33, skan ZAP tylko lokalnie |
| `.kiro/` | steering, specs etapów, skills, agent review, hook |

Nowa aplikacja: `backend/apps/<nazwa>/`, `label` = nazwa katalogu.

## API

Jedna instancja `NinjaAPI` pod `/api/` (OpenAPI: `/api/openapi.json`, docs `/api/docs` tylko z
`DEBUG`). Domyślne uwierzytelnienie: sesja Django (`django_auth`, sprawdza CSRF dla metod
modyfikujących). Endpointy publiczne mają `auth=None` i same wymuszają CSRF.

| Prefiks | Router |
|---|---|
| `/api/config/` | publiczna konfiguracja dla SPA + ciasteczko CSRF |
| `/api/auth/` | `request-link/`, `verify-token/`, `verify-code/`, `signup/`, `google/` (+ `start/`, `signup/`), `me/`, `logout/`, `me/deletion/` (przeszkody), `me/delete-request/`, `delete-account/` |
| `/api/apartments/` | mieszkania, `cover/`, `{id}/rooms/`, `{id}/tenancies/` (+ `archive/`, `replace/`, `invite/`, `revoke-access/`, `remove/`), `{id}/transfer-code/`, `{id}/transfer/`, `{id}/payment-code/` |
| `/api/apartments/overview/`, `/api/apartments/{id}/dashboard/`, `/api/apartments/{id}/reports/pdf/` (router `reports`, zarejestrowany **przed** `apartments`: `{apartment_id}` Ninja to konwerter `str`) | lista mieszkań przełącznika, pulpit, raport PDF (`year`, `month`, `scope`, `lang`) |
| `/api/ownership-transfers/` (+ `{id}/respond/`, `{id}/cancel/`) | oczekujące przekazania użytkownika (nadane i otrzymane) |
| `/api/apartments/{id}/` (router `utilities`, pełne ścieżki) | `utilities/`, `meters/`, `tariffs/` (+ `clone/`), `billing-periods/` (+ `entries/`, `reading-suggestions/`, `recalculate/`, `publish/`, `reopen/`), `analytics/utilities/` |
| `/api/shares/{id}/` (+ `payments/`, `export-pdf/`), `/api/payments/{id}/` | udziały, wpłaty, PDF rachunku (`lang=pl\|en`) |
| `/api/tenancies/{id}/exclusions/` | wykluczenia z mediów |
| `/api/apartments/{id}/expenses/` (router `expenses`) | zakupy, `summary/`, `equalize-join/`, `rollover-year/` |
| `/api/apartments/{id}/` (router `cleaning`) | `cleaning-duties/`, `cleaning-slots/` (+ `generate-rotation/`, `{id}/assignments/`), `cleaning-assignments/{id}/`, `cleaning-bookings/` (rezerwacja mieszkańca), `cleaning-week/` (pierwszy dzień tygodnia) |
| `/api/cleaning-assignments/{id}/status/`, `/api/cleaning-bookings/{id}/` (odwołanie), `/api/cleaning-swaps/` (`?apartment_id=&status=`; + `respond/`, `cancel/`) | odhaczanie, rezerwacje i zamiany (członkostwo sprawdzane po obiekcie) |
| `/api/apartments/{id}/maintenance/` (router `maintenance`) | pozycje serwisowe, `{id}/mark-done/` |
| `/api/apartments/{id}/waste/` (router `waste`) | terminy wywozu śmieci: lista od–do, dodanie wielu dat, `{id}/`, wyczyszczenie przyszłych terminów frakcji |
| `/api/apartments/{id}/audit/` (router `audit`) | dziennik zmian (`module`, `object_id`, `action`; strony kursorowe) |
| `/api/notifications/` | lista (`unread_only`, `page_size`, `cursor`), `mark-read/`, `settings/` (kanały i kategorie), `telegram/` (+ `link/`, `check/`), `whatsapp/` (+ `test/`) |
| `/api/usage/` (router `usage`) | `events/` (zapis z przeglądarki, każdy zalogowany), `stats/?days=` (tylko superuser) |

## Mapa steeringu (`.kiro/steering/`)

- Zawsze: `product.md`, `tech.md`, `structure.md`, `code-style.md`, `research-first.md`, `git.md`,
  `workflow.md`, `mikrus.md` (zakaz pentestów i testów obciążeniowych na serwerze).
- `inclusion: auto` (wczytaj `load_resource`, gdy temat dotyczy): `testing.md` przed uruchamianiem
  lub pisaniem testów, `subagents.md` przed delegowaniem, `frontend.md` przy kodzie w `frontend/`.
- `inclusion: manual` (czytaj narzędziem read): `kiro-config.md` przed zmianą czegokolwiek w
  `.kiro/` albo w uprawnieniach.
