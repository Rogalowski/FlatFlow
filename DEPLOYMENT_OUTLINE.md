# FlatFlow — Wstępny zarys deploymentu i skryptów utrzymaniowych

> **Status:** Wstępny zarys koncepcyjny — lustrzanka skryptów (`deploy.sh`, `scripts/*`, `backend/scripts/*`, `.gitattributes`, `.gitignore`, `.pre-commit-config.yaml`) została przeniesiona do repozytorium; kod aplikacji, zależności, `.env*` oraz docelowy serwer i porty czekają na kolejne etapy.  
> **Punkt odniesienia:** Architektura i skrypty z projektu **Imponderium**, zaadaptowane pod potrzeby **FlatFlow** (Django 5 + Django Ninja + PostgreSQL + Vue 3 / Vite).

---

## 1. Założenia główne (model wdrożenia z Imponderium)

1. **Bezpośredni deploy na VPS (mikr.us / Ubuntu) — bez Dockera w produkcji:**
   - Aplikacja działa pod dedykowanym użytkownikiem systemowym **bez uprawnień `root`** i bez `sudo` (np. `flatflow-test` oraz `flatflow`), w izolowanym katalogu (`/cytrus/mieszkownik-test`, `/cytrus/mieszkownik`, uprawnienia `chmod 700`).
   - Usługi zarządzane są przez **user systemd** (`~/.config/systemd/user`, polecenia `systemctl --user`, wymagane jednorazowo `loginctl enable-linger <user>`).
   - Serwer WSGI to **`gunicorn`** za reverse-proxy hostingu (np. mikr.us proxy terminujące HTTPS z `X-Forwarded-Proto` i `X-Forwarded-For`).
2. **Python bez roota na serwerze (`~/.local/opt`):**
   - Wersja (`major.minor`) na serwerze wynika z lokalnego `backend/.venv`, na którym przeszła bramka jakości.
   - Skrypt wdrożeniowy pobiera gotowy CPython z `python-build-standalone` (z weryfikacją `SHA256SUMS`) do `~/.local/opt` użytkownika aplikacji — zawsze najnowszą poprawkę bezpieczeństwa danej linii.
3. **Frontend budowany lokalnie (wzorzec `django-vite` + `WhiteNoise`):**
   - Na serwerze **nie instaluje się Node.js ani `pnpm`** (oszczędność ~700 MB RAM na małym VPS).
   - `vite build` wykonuje się lokalnie na `node_modules` zgodnym z `frontend/pnpm-lock.yaml`, z wstrzykniętym `APP_ENV` docelowego środowiska.
   - Django renderuje powłokę SPA (`templates/index.html`) z manifestu `frontend/dist/.vite/manifest.json` (`DEV_MODE=0`), a statyki i pliki `dist/` serwuje **`WhiteNoise`** (`WHITENOISE_ROOT`).
4. **Deterministyczne, zahashowane paczki i lokalna bramka przed każdym deployem:**
   - Serwer instaluje wyłącznie `backend/requirements-lock.txt` przez `pip install --require-hashes` (brak rozwiązywania zależności na produkcji).
   - Każdy deploy lokalnie uruchamia bramkę jakości (`predeploy_check.sh`) i nie dopuszcza do wysyłki przy jakimkolwiek błędzie.
5. **Lekkie zadania okresowe przez `systemd --user` timer (bez Redisa/Celery w MVP):**
   - FlatFlow w MVP nie wymaga Redisa ani Celery (wysyłka maili Magic Link na żądanie, powiadomienia cykliczne przez `manage.py send_reminders`).
   - Zamiast systemowego `cron` (który bywa uciążliwy w konfiguracji bez roota), `deploy.sh` automatycznie instaluje bezrootowe timery `systemd --user` — dokładnie tak, jak w wariancie bez Redisa w Imponderium.

---

## 2. Zestaw skryptów i plików konfiguracyjnych (mapa z Imponderium → FlatFlow)

### 2.1. Skrypty główne (`/deploy.sh` i `/scripts/*`)

| Plik | Rola i działanie (wzorzec z Imponderium) | Adaptacja dla FlatFlow |
|---|---|---|
| `deploy.sh` | Główny skrypt wdrożenia z lokalnego komputera (`./deploy.sh <test\|prod> [--with-audit\|--skip-audit\|--audit-only]`).<br>1. **Preflight SSH na VPS:** blokada `root`, test `linger` i `systemctl --user`, brak starych usług systemowych i obcych procesów, `chmod 700` na katalogu aplikacji i `chmod 600` na `backend/.env`.<br>2. **Kontrola wersji runtime:** porównanie lokalnych Python/Node/`pnpm` z serwerem (`.deploy-runtime`) i upstreamem.<br>3. **Opcjonalny audyt** (`scripts/audit.sh`) i **obowiązkowa bramka** (`scripts/predeploy_check.sh`).<br>4. **Lokalny build frontendu** do katalogu tymczasowego + weryfikacja `.vite/manifest.json`.<br>5. **Pakowanie i `scp`:** źródła `backend/` + `frontend/` (bez `.venv`, `node_modules`, `.env`, lokalnego `dist`, `staticfiles`) + zbudowany `frontend/dist`.<br>6. **Na serwerze:** instalacja Pythona do `~/.local/opt`, lustrzana synchronizacja źródeł (`rsync --delete` z zachowaniem `.env`, `.venv`, `media/`, `staticfiles/`, bieżącego `dist`), walidacja UTF-8 pliku `.env`, odbudowa `.venv`, `pip install --require-hashes -r requirements-lock.txt`, `manage.py check --deploy`, `migrate --noinput`, `collectstatic --noinput`, atomowa podmiana `frontend/dist`, zapis i restart unitów `systemd --user`, zapis `.deploy-runtime` (od tej chwili `watch_log` zgłasza zmienione pliki), `manage.py smoke_live --probes` i sprzątanie starych Pythonów. | • Usunięcie kroków specyficznych dla Imponderium (`export:chapters`, `seed_chapters`, Celery/Beat/Furgonetka/Stripe).<br>• W sekcji timerów `systemd --user`: instalacja timera przypomnień `flatflow-<env>-reminders.timer` (uruchamiającego `manage.py send_reminders` + `clearsessions`) oraz timera kopii bazy `flatflow-<env>-backup.timer`.<br>• Scalanie `backend/media/` (bez `--delete`), aby nie skasować wgranych okładek mieszkań (`Apartment.cover_image`). |
| `scripts/setup_dev.sh` | Idempotentny skrypt lokalnego środowiska i **aktualizacji paczek** (Windows Git Bash / Linux):<br>• **Domyślnie (sync):** weryfikacja Node/npm, instalacja `pnpm` z `packageManager`, utworzenie lokalnej bazy PostgreSQL z `DATABASE_URL`, utworzenie/naprawa `backend/.venv`, instalacja `requirements-dev.txt` + `requirements-lock.txt` (z `uv` i obsługą zablokowanych `.exe` na Windows przez `run_without_locked_exes`), `migrate`, idempotentny seed, `pnpm install --frozen-lockfile`, raport nowszych linii Node/Pythona.<br>• **`--update`:** backup plików zależności do `.deps-backup/<data>/` (rotacja 5 kopii); aktualizacja paczek frontendu i `pnpm` w obrębie tej samej wersji głównej (lub minor dla `0.x`) z automatycznym pomijaniem konfliktów `peerDependencies` + `pnpm audit --fix update`; regeneracja `requirements-lock.txt` przez `uv pip compile --universal --generate-hashes --upgrade` i podbicie pinów `requirements-dev.txt` z automatycznym pomijaniem konfliktów (Django ograniczone do linii LTS `X.2`); na końcu `audit.sh` + `predeploy_check.sh`.<br>• **`--update-major`:** jak `--update` + interaktywne pytania `[t/N]` o podbicie wersji głównych.<br>• **`--restore [KAT]`:** cofnięcie plików zależności (z kopii `.deps-backup/`) wraz z przywróceniem `pnpm` i `.venv` na odpowiednią linię Pythona (zapisując stan bieżący w `pre-restore`). | • Zamiast `manage.py seed --keep` z Imponderium: uruchomienie idempotentnego `manage.py seed_2026 --file ...` (lub przełącznika `--keep` / trybu deweloperskiego, który nie nadpisuje ręcznych danych testowych przy powtórnym uruchomieniu `setup_dev.sh`).<br>• Zamiast kroku `graphify-ensure.cjs`: pominięty (chyba że zdecydujesz się używać `graphify` również w FlatFlow).<br>• Obsługa zarówno natywnego lokalnego PostgreSQL, jak i (opcjonalnie) bazy z `docker-compose.yml` — zależnie od decyzji w sekcji 5. |
| `scripts/runtime_versions.sh` | Współdzielona biblioteka bash: pobiera najnowsze wersje z `nodejs.org/dist` i `python-build-standalone` (`SHA256SUMS`), porównuje wersje (`ver_gt`) i czyta `packageManager` + `@types/node` z `frontend/package.json`. | Przeniesienie praktycznie 1:1 bez zmian domenowych. |
| `scripts/predeploy_check.sh` | Bramka jakości uruchamiana przed każdym deployem (bez możliwości pominięcia):<br>• **Backend:** sprawdza, czy `requirements-lock.txt` spełnia zakresy z `requirements.txt` + `requirements-prod.txt` oraz czy `backend/.venv` ma dokładnie wersje z locka; następnie `ruff check .`, `ruff format --check .`, `mypy .` (strict), `pytest -q`.<br>• **Frontend:** `CI=true pnpm install --frozen-lockfile`, `pnpm check` (`vue-tsc --noEmit && eslint . && vitest run`). | • Dodanie do bramki (lub do `pnpm check`) weryfikacji aktualności schematu OpenAPI Django Ninja i wygenerowanych typów TypeScript (`openapi-typescript`), aby frontend i backend nie rozjechały się przed buildem. |
| `scripts/audit.sh` | Lokalny audyt bezpieczeństwa (uruchamiany ręcznie, przy `setup_dev.sh --update` lub przez `deploy.sh --with-audit`):<br>• Blokuje przy: podatnościach w `backend/requirements-lock.txt`, na które jest wydanie z poprawką (`pip-audit --require-hashes`; bez takiego wydania tylko wypisuje), podatnościach `high+` w produkcyjnych paczkach frontendu (`pnpm audit --prod --audit-level high`), problemach `medium+` w kodzie Pythona (`bandit -c pyproject.toml -r . -ll`).<br>• Raportuje: podatności w `devDependencies` i `pnpm outdated`.<br>• Zapisuje timestamp w `.last-audit`. | Przeniesienie 1:1 (dostosowanie ścieżek i ewentualnie nazwy projektu). |

### 2.2. Skrypty serwerowe w `backend/scripts/`

| Plik | Rola i działanie (wzorzec z Imponderium) | Adaptacja dla FlatFlow |
|---|---|---|
| `backend/scripts/backup_db.sh` | Codzienna kopia PostgreSQL (`systemd --user` timer ok. 03:30):<br>• `umask 077`, wczytuje `PG*` z `db_env.py` (hasło poza linią poleceń).<br>• Usuwa kopie starsze niż `BACKUP_KEEP_DAYS` (domyślnie 29 dni) przed nowym zrzutem.<br>• Wykonuje `pg_dump --format=custom --no-owner --no-acl` do pliku `.partial`, weryfikuje czytelność przez `pg_restore --list`, atomowo przenosi do `~/backups/<app_dir>/db-RRRRMMDD-GGMMSS.dump`.<br>• Przy błędzie wywołuje `manage.py backup_alert` i kończy się błędem. | Przeniesienie 1:1. |
| `backend/scripts/db_env.py` | Parsuje `DATABASE_URL` przez `django-environ` i wypisuje `export PGHOST=... PGPASSWORD=...` (bezpieczne przekazanie hasła do `pg_dump`/`psql`). | Przeniesienie 1:1. |
| `backend/scripts/restore_check.sh` | Test odtworzenia kopii zapasowej:<br>• Sprawdza `pg_restore --list` na najnowszym dumpie.<br>• Jeśli użytkownik DB ma prawo `CREATEDB`, tworzy tymczasową bazę `<baza>_restorecheck`, odtwarza zrzut, liczy tabele oraz rekordy i kasuje bazę tymczasową. | Zmiana zapytania kontrolnego na właściwą tabelę użytkowników w FlatFlow (np. `users_user` / `apartments_apartment` zamiast `accounts_user`). |

### 2.3. Mechanizmy w `backend/config/` i kontrola konfiguracji

1. **Izolacja testów od `.env` (`backend/.env.pytest` + `test_settings_isolation.py`):**
   - Pod `pytest` plik `settings.py` ładuje najpierw deterministyczny, bezsekretowy profil `backend/.env.pytest` (w repozytorium) z nadpisaniem lokalnego `.env` — zostawia tylko `DATABASE_URL`, `CONN_MAX_AGE` i `DB_STATEMENT_TIMEOUT_MS`.
   - Test automatyczny pilnuje, żeby każdy nowy klucz `env(...)` w `settings.py` trafił do `.env.pytest`, a szablony `.env.{dev,test,prod}.example` zawierały wyłącznie znaki ASCII (ochrona przed błędem `UnicodeDecodeError` przy wklejaniu przez SSH na serwer).
2. **Sprawdzenie konfiguracji przed migracją (`manage.py check --deploy` w `config/checks.py`):**
   - Waliduje `backend/.env` na serwerze zanim ruszy migracja i restart:
     - `APP_ENV` (`dev` / `test` / `prod`), `DEBUG=False`, `DEV_MODE=0` na produkcji, `SECRET_KEY` nie z repozytorium, brak niepodmienionych placeholderów (`HASLO`).
     - `EMAIL_BACKEND` na `test`/`prod` nie może być `console`/`locmem`/`dummy` (bez realnego SMTP nie zadziała **Magic Link**, zaproszenia lokatorów ani przypomnienia o rozliczeniach).
     - Spójność par kluczy (np. `BASIC_AUTH_USER` + `BASIC_AUTH_PASSWORD` dla stagingu), `SITE_URL` w `https://` i zgodne z `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS`, ustawione `NUM_PROXIES` / `TRUSTED_PROXY_IPS` (dla poprawnego rate-limitingu `/api/auth/request-link/` po prawdziwym IP klienta, a nie IP proxy).
     - Wykrywanie `ALLOW_PUBLIC_SIGNUP=True` na starcie (ostrzeżenie informacyjne, jeśli docelowo ma być `False`).
3. **Sondy po restarcie (`manage.py smoke_live --probes` w `config/live_checks.py`):**
   - Tylko odczyt — bez wysyłania maili i modyfikacji bazy:
     - GET `/` + weryfikacja skryptu z builda (`manifest.json`), GET `/api/health/` (lub publiczny endpoint configu/statusu), ciasteczko CSRF, statyka Django Admin, bramka Basic Auth na `test`.
     - Sonda SMTP (logowanie bez wysyłki wiadomości), sprawdzenie przekierowania `http:// -> 301 https://` oraz braku pętli przekierowań `https://` (`X-Forwarded-Proto`).
4. **Komendy pomocnicze (`config/management/commands/`):**
   - `runserver.py` — dedykowany domyślny port lokalny dla FlatFlow (np. `40088`, aby nie kolidował z `40077` Imponderium).
   - `backup_alert.py` — powiadomienie właściciela o nieudanym backupie bazy.
   - `watch_log.py` — strażnik logów: mail przy błędach, podejrzanym ruchu i śladach włamania (timer co 10 min) i raport dzienny (08:05).
   - `send_reminders.py` (wymagany w specyfikacji FlatFlow) — wywoływany cyklicznie przez timer `systemd --user`: zaległe wpłaty po `due_date`, harmonogram sprzątania (niedziela 18:00 + konkretny dzień 08:00), alerty serwisowe (7 dni przed i po terminie, max co 14 dni), wywóz śmieci (18:00 dnia poprzedniego).

### 2.4. Zarządzanie zależnościami, jakością i higieną gita

- **`backend/requirements.txt`** — zakresy paczek runtime (np. `Django~=5.2`, `django-ninja`, `psycopg[binary]`, `WeasyPrint` lub `reportlab`, `openpyxl`, `django-environ`, `whitenoise`).
- **`backend/requirements-prod.txt`** — zależności wyłącznie produkcyjne (np. `gunicorn`), ponieważ `gunicorn` nie uruchamia się natywnie na Windows, ale trafia do wspólnego `requirements-lock.txt`.
- **`backend/requirements-dev.txt`** — przypięte narzędzia jakości (`ruff`, `mypy`, `django-stubs`, `pytest`, `pytest-django`, `bandit`, `pip-audit`, `pre-commit`).
- **`backend/requirements-lock.txt`** — wygenerowany przez `uv pip compile --universal --generate-hashes` (sumy SHA-256).
- **`frontend/package.json` + `frontend/pnpm-lock.yaml`** — przypięte `packageManager: "pnpm@..."` z hashem `sha512`, skrypty `dev`, `build`, `typecheck`, `check`, `lint`, `test`, `gen:api` (`openapi-typescript`).
- **`backend/pyproject.toml`** — konfiguracja `ruff` (lint + format), `bandit`, `mypy` (`strict = true`, `mypy_django_plugin` + `pydantic.mypy` dla Django Ninja / Pydantic v2), `pytest`.
- **`.gitattributes`** — wymuszenie końców linii **`LF`** (`text eol=lf`) dla `*.sh`, `deploy.sh`, `scripts/git-hooks/*`, aby skrypty edytowane na Windows nigdy nie psuły się na Linuxie przez `CRLF`.
- **`.gitignore`** — wykluczenia dla `.venv`, `node_modules`, `frontend/dist`, `backend/.env` (i `.env.test`/`.env.prod`), `backend/media/`, `backend/staticfiles/`, `/.last-audit`, `/.deps-backup/`.
- **`.pre-commit-config.yaml`** — `ruff-check`, `ruff-format` oraz **`gitleaks`** (blokada przed przypadkowym wypchnięciem `.env`, tokenów lub danych prywatnych z arkusza/bazy).

---

## 3. Rozbieżności między obecną specyfikacją FlatFlow a architekturą Imponderium (do uzgodnienia)

W dokumentacji FlatFlow (`claude.md` i `FlatFlow_Specyfikacja_Final.docx`) pojawiają się elementy, które różnią się od schematu wypracowanego w Imponderium:

1. **Docker Compose w dev vs natywny PostgreSQL:**
   - Specyfikacja FlatFlow wymienia `docker-compose.yml` (PostgreSQL 16) w dev.
   - Imponderium używa lokalnego PostgreSQL (18) bez Dockera, a `setup_dev.sh` sam zakłada bazę z `DATABASE_URL`.
   - *Rekomendacja:* Używać jednolitego `DATABASE_URL` w `.env`, co pozwala pracować zarówno na lokalnym PostgreSQL (domyślnie w `setup_dev.sh`), jak i na kontenerze z `docker-compose.yml`, jeśli ktoś go preferuje.
2. **Nginx i systemowy `cron` vs `WhiteNoise` i `systemd --user` na mikr.us:**
   - Specyfikacja FlatFlow wspomina „Nginx, Gunicorn, systemd, cron”.
   - W Imponderium na mikr.us proxy hostingu obsługuje HTTPS przed aplikacją, statyki i zbudowane SPA serwuje `WhiteNoise` bezpośrednio z `gunicorn`, a zamiast `cron` działają timery `systemd --user` (co nie wymaga uprawnień `root` i łatwiej integruje się z `deploy.sh`).
   - *Rekomendacja:* Przyjąć wzorzec Imponderium (`gunicorn` + `WhiteNoise` + `systemd --user` timery), bez ręcznego utrzymywania vhostów Nginx i wpisów `crontab` na VPS.
3. **WeasyPrint vs systemowe biblioteki na VPS:**
   - FlatFlow zakłada **WeasyPrint** do rachunków PDF. W odróżnieniu od `reportlab` (czysty Python w Imponderium), WeasyPrint wymaga na Ubuntu bibliotek C/systemowych (`libpango-1.0-0`, `libpangoft2-1.0-0`, `libharfbuzz0b`, `libcairo2`, `libgdk-pixbuf-2.0-0` + czcionki wspierające polskie znaki).
   - *Konsekwencja wdrożeniowa:* Te pakiety musi jednorazowo zainstalować `root` na VPS (i trzeba je dopisać do checklisty przygotowania serwera), a `deploy.sh` / `smoke_live` mogą sprawdzać, czy import `weasyprint` działa na serwerze.
4. **Częstotliwość timera przypomnień:**
   - Specyfikacja przewiduje przypomnienia dzienne (zaległości, alerty serwisowe o stałej porze) oraz sprzątanie: **niedziela 18:00** (plan tygodnia) i **08:00** w dniu zadania.
   - Zamiast uruchamiania skryptu raz dziennie (gdzie łatwo pominąć 08:00 lub 18:00), timer `systemd --user` może odpalać `manage.py send_reminders` np. co 15–30 minut (idempotentnie, z zapisem w bazie, że przypomnienie na dany dzień/tydzień już wyszło), dokładnie jak timer `-maintenance` w Imponderium.

---

## 4. Środowiska i zmienne `.env` specyficzne dla FlatFlow

| Środowisko | `APP_ENV` | Przeznaczenie | Port / host | Uwagi |
|---|---|---|---|---|
| **DEV** | `dev` | Praca lokalna (`DEV_MODE=1`, Vite HMR) | `localhost:40088` (Django) + `:5173` (Vite) | Linki Magic Link w konsoli, `ALLOW_PUBLIC_SIGNUP` wg testów |
| **TEST** *(opcjonalne)* | `test` | Staging na VPS przed produkcją (`DEV_MODE=0`) | do ustalenia (np. `test.flatflow...`) | Bramka Basic Auth, osobna baza DB, temat maili z `[TEST]` |
| **PROD** | `prod` | Wersja produkcyjna (`DEV_MODE=0`, `DEBUG=False`) | do ustalenia (docelowa domena FlatFlow) | `ALLOW_PUBLIC_SIGNUP=True` (decyzja usera 23.12.2026), `SECURE_SSL_REDIRECT=True`, realny SMTP |

Kluczowe zmienne w `backend/.env` dla FlatFlow:
- Rdzeń: `APP_NAME=FlatFlow`, `APP_ENV`, `DEBUG`, `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `DEV_MODE`, `VITE_DEV_SERVER_URL`.
- Rejestracja i sesja: `ALLOW_PUBLIC_SIGNUP=False`, `SESSION_COOKIE_AGE=2592000` (30 dni wg specyfikacji), `MAGIC_LINK_LOGIN_TTL_MINUTES=15`, `MAGIC_LINK_INVITE_TTL_HOURS=24`.
- Baza: `DATABASE_URL`, `CONN_MAX_AGE`, `DB_STATEMENT_TIMEOUT_MS`.
- Proxy i bezpieczeństwo: `NUM_PROXIES`, `TRUSTED_PROXY_IPS`, `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `CSP_ENABLED`, `CSP_REPORT_ONLY`, `BASIC_AUTH_USER`/`BASIC_AUTH_PASSWORD` (tylko `test`).
- Poczta (krytyczne dla Magic Link i powiadomień): `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`.
- Opcjonalne alerty operacyjne (błędy 500 / błąd backupu): `TELEGRAM_ALERTS_ENABLED`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`.

---

## 5. Plan wprowadzania infrastruktury w trakcie prac (powiązanie z Etapami 1–5)

1. **Etap 1 (Fundament projektu):**
   - `.gitattributes`, `.gitignore`, `.pre-commit-config.yaml`, `backend/pyproject.toml`.
   - `backend/requirements.txt`, `requirements-prod.txt`, `requirements-dev.txt`, `requirements-lock.txt` + `frontend/package.json`, `pnpm-lock.yaml`.
   - `backend/.env.pytest`, `backend/.env.{dev,test,prod}.example`, `test_settings_isolation.py`.
   - `scripts/runtime_versions.sh`, `scripts/setup_dev.sh`, `scripts/predeploy_check.sh`.
   - Konfiguracja `django-vite` + `WhiteNoise` w `config/settings.py` i `config/views.py`.
2. **Etap 2–3 (Domena, PDF, przypomnienia):**
   - Idempotentna obsługa `seed_2026` w `setup_dev.sh`.
   - Weryfikacja zależności WeasyPrint (lokalnie + dokumentacja paczek OS dla VPS).
   - Komenda `manage.py send_reminders` gotowa do cyklicznego odpalania przez timer bez duplikacji wysyłek.
3. **Etap 4–5 (Frontend i wdrożenie na VPS):**
   - Integracja sprawdzania typów OpenAPI w `predeploy_check.sh`.
   - `scripts/audit.sh`, `backend/config/checks.py`, `backend/config/live_checks.py` + `manage.py smoke_live`.
   - `backend/scripts/{backup_db.sh,db_env.py,restore_check.sh}` + `manage.py backup_alert`.
   - `deploy.sh` + jednorazowa konfiguracja użytkownika/bazy/proxy na VPS oraz test odtworzenia kopii (`restore_check.sh`).

---

## 6. Kwestie do ustalenia przed startem Etapu 1

1. **Środowiska i VPS:** Czy FlatFlow będzie miał oba środowiska (`test` + `prod` na mikr.us), czy na start tylko lokalny `dev` + `prod`? Jakie są docelowe domeny, porty i użytkownicy SSH?
2. **Lokalny PostgreSQL:** Czy w dev trzymamy się natywnego PostgreSQL + `setup_dev.sh` (jak w Imponderium), czy dodatkowo zostawić `docker-compose.yml`?
3. **Silnik PDF:** Czy zostajemy przy **WeasyPrint** (ładniejsze szablony HTML/CSS, ale wymaga pakietów systemowych `pango`/`cairo` na VPS i na Windows przy dev), czy rozważamy **ReportLab** (czysty Python, zero zależności OS, jak w Imponderium)?
4. **Alerty operacyjne:** Czy przy błędach 500 i awarii backupu wystarczą maile, czy chcesz także alerty na **Telegram** (jak w Imponderium)?
5. **Narzędzia repozytorium:** Czy włączamy od Etapu 1 `.pre-commit-config.yaml` (`ruff` + `gitleaks`) i czy potrzebujesz lokalnego portu innego niż `40077` (np. `40088`)?
