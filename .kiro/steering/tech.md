---
inclusion: always
---

# Stack i komendy

Prawdą o wersjach są `backend/requirements*.txt` (zakresy), `backend/requirements-lock.txt`
(dokładne wersje z hashami, instalowane na serwerze) i od Etapu 4 `frontend/package.json`.

| Warstwa | Technologia |
|---|---|
| Backend | Python 3.15 (`backend/.venv`; lokalnie 3.15.3), Django 6.1, Django Ninja 1.8 (Pydantic 2), django-environ, Pillow, openpyxl (seed), ReportLab 5.1 (PDF; nie WeasyPrint ze spec — N1 Etapu 3), django-vite 3.2 (powłoka SPA), WhiteNoise 6.12 (statyka i build frontendu z gunicorna — W1 Etapu 5), cryptography 51 (Fernet: sekrety WhatsApp w bazie — K4 Etapu 7); Telegram i CallMeBot przez `urllib` (bez klienta HTTP) |
| Baza | PostgreSQL 19 lokalnie, na serwerze PostgreSQL mikr.us `mws03.mikr.us:53337` (wersja do sprawdzenia), `psycopg` 3; `DATABASE_URL` w `backend/.env` |
| Jakość | ruff (lint + format, line 100), mypy strict (django-stubs 6.1), pytest + pytest-django, Playwright 1.66 + pytest-playwright (E2E, Chromium — W4 Etapu 5), bandit, pip-audit, pre-commit (ruff + gitleaks); frontend: vue-tsc, ESLint 10 (eslint-plugin-vue, `vue/no-bare-strings-in-template`), Vitest 5 + jsdom |
| Frontend | Node 26 (lokalnie 26.15.1), pnpm 12.30.1 (`packageManager`), Vite 8, Vue 3.5 `<script setup lang="ts">`, TypeScript 5.9 (nie 7: typescript-eslint i openapi-typescript), Vue Router 5, Pinia 4, vue-i18n 11, Tailwind 4 i własne komponenty na natywnych elementach (bez biblioteki UI — F12 Etapu 4, PrimeVue usunięte), `@lucide/vue`, Chart.js 4 + vue-chartjs, `ical.js` 2 (odczyt pliku `.ics`, osobny plik ładowany przy imporcie — Etap 13), openapi-typescript 7 + openapi-fetch (decyzje F1–F23 Etapu 4) |
| Serwer | VPS mikr.us bez roota: gunicorn (`requirements-prod.txt`) za proxy hostingu (HTTPS), timery `systemd --user` (przypomnienia, kopia bazy); `deploy.sh` (Etap 5) |

Django 6.1 (nie LTS; spec mówi 5.x, zmiana uzgodniona z userem — D1 Etapu 1). Maile konfiguruje
`MAILERS` (format Django 6.1), nie przestarzałe `EMAIL_BACKEND` / `EMAIL_HOST`; ostrzeżenia
`RemovedInDjango2028Warning` traktuj jako błąd do poprawienia.

## Shell (Windows PowerShell 5.1)

- Ścieżka repo zawiera półpauzę (`FlatFlow — kopia`): w poleceniach podawaj `cwd` zamiast wklejać
  ścieżkę, a wyjście `cmd` pokazuje ją jako krzaki (to tylko wyświetlanie).
- Python zawsze z venv: `backend\.venv\Scripts\python.exe` (cwd `backend`: `.venv\Scripts\python.exe`).
- Testy i bramka: skill `backend-gate` (podaje prawdziwy kod wyjścia i podsumowanie). PowerShell 5.1
  traktuje każdą linię stderr natywnego programu jako błąd, więc „Exit Code: 1” bywa fałszywy.
  Inne długie komendy: `cmd /c "<komenda> > %TEMP%\out.log 2>&1"; "exit $LASTEXITCODE"`, potem
  przeczytaj plik.
- Nie przepuszczaj wyjścia Pythona przez `Select-String` / `findstr` (zawiesza shell). `>` w
  PowerShellu pisze UTF-16; pliki dla narzędzi zapisuj `[IO.File]::WriteAllText` z
  `New-Object System.Text.UTF8Encoding($false)` (bez BOM).
- Skrypty `scripts/*.sh` i `deploy.sh` są dla Git Bash (`bash scripts/setup_dev.sh`), końce linii LF
  (`.gitattributes`).
- Reguły uprawnień usera (`kiro-config.md`): agent nie czyta i nie pisze plików `.env` / `.env.*`,
  nie uruchamia serwera (`manage.py run*`), nie używa `curl` / `Invoke-WebRequest`. Treść plików
  `.env*` przygotowujesz w odpowiedzi, a zapisuje ją user.

## Komendy backendu (cwd `backend`)

| Komenda | Co robi |
|---|---|
| skill `backend-gate` | ruff check, ruff format --check, mypy, pytest, frontend (`pnpm check && pnpm build`) i e2e (`pytest -m e2e e2e`) — całość albo wybrane kroki |
| `.venv\Scripts\python.exe manage.py export_openapi` | schemat API do `frontend/src/api/openapi.json`; potem `pnpm api:types` (cwd `frontend`) |
| `.venv\Scripts\python.exe manage.py makemigrations <app>` | migracje po zmianie modeli; sprawdź wygenerowany plik |
| `.venv\Scripts\python.exe manage.py migrate` | migracje na bazie z `DATABASE_URL` |
| `.venv\Scripts\python.exe manage.py check` | system checks Django |
| `manage.py runserver` | serwer dev na `127.0.0.1:40088` — uruchamia **tylko user** |
| `bash scripts/setup_dev.sh` | idempotentna synchronizacja środowiska (baza, venv z locka, migrate, seed, pnpm) — wymaga `frontend/package.json`, działa od Etapu 4 |
| `bash scripts/setup_dev.sh --update` | aktualizacja paczek w zakresach + audyt + bramka (od Etapu 4) |
| `bash scripts/predeploy_check.sh` | pełna bramka przed deployem (backend + frontend, od Etapu 4) |
| `graphify query "<question>"`, `explain`, `path`, `affected` | pytania o strukturę kodu (cwd: korzeń repo; po angielsku, słowami z kodu) — przed grepem; `GRAPHIFY.md` |

## Komendy frontendu (cwd `frontend`)

| Komenda | Co robi |
|---|---|
| `pnpm install` | paczki z `pnpm-lock.yaml` (nowa paczka: `pnpm add` — najpierw powiedz co i po co) |
| `pnpm dev` | Vite na 40089 (HMR) — uruchamia **tylko user**, obok `runserver`; strona z http://localhost:40088 |
| `pnpm check` | vue-tsc + eslint + vitest + `api:check` (jest w skillu `backend-gate`, krok `frontend`) |
| `pnpm build` | `dist/` + `dist/.vite/manifest.json` dla django-vite |
| `pnpm api:types` | `src/api/schema.d.ts` z `src/api/openapi.json` |
| `pnpm api:check` | czy `src/api/schema.d.ts` odpowiada `src/api/openapi.json` (bez zapisu) |

## Zależności

Nowa paczka lub zmiana wersji: najpierw powiedz co i po co, wpisz zakres do `requirements.txt`
(runtime), `requirements-prod.txt` (tylko serwer) albo pin do `requirements-dev.txt` (narzędzia), w tej
samej zmianie przegeneruj lock i zainstaluj (cwd `backend`):

```powershell
.venv\Scripts\uv.exe pip compile requirements.txt requirements-prod.txt --universal --python .venv\Scripts\python.exe --python-version 3.15 --generate-hashes --quiet --custom-compile-command "bash scripts/setup_dev.sh --update" --output-file requirements-lock.txt
.venv\Scripts\uv.exe pip install --python .venv\Scripts\python.exe --quiet -c requirements-lock.txt -r requirements-dev.txt
.venv\Scripts\uv.exe pip install --python .venv\Scripts\python.exe --quiet --require-hashes -r requirements-lock.txt
```

Bez `--upgrade` uv zostawia wersje już zapisane w locku. Potem pełna bramka (`backend-gate`).
