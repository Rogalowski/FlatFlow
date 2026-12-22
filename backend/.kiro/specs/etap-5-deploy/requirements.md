# Etap 5 — Testy E2E i deploy: wymagania

Źródło: `docs/FlatFlow_Specyfikacja.md` §2 (wdrożenie: VPS Ubuntu, Nginx, Gunicorn, systemd,
backupy pg_dump), §6 (cron przypomnień), §10 (Etap 5); `DEPLOYMENT_OUTLINE.md` §1–§5 (wzorzec
Imponderium); decyzje D3, D4, D6, D25 (Etap 1), N1 (Etap 3), F1, F19 (Etap 4).

DoD ze specyfikacji: FlatFlow działa produkcyjnie pod HTTPS z wysyłką maili, powiadomieniami i
kopiami zapasowymi bazy.

## R1. Konfiguracja produkcyjna

- R1.1 `DEBUG=False`, HTTPS za reverse proxy: Django rozpoznaje https z `X-Forwarded-Proto`,
  przekierowuje http → https, wysyła HSTS; ciasteczka sesji i CSRF z flagą Secure; IP klienta do
  rate limitu z `X-Forwarded-For` (D6).
- R1.2 `ALLOW_PUBLIC_SIGNUP=False` na starcie (§2, §3).
- R1.3 Na produkcji działają: statyka Django (admin), build frontendu (`frontend/dist`) i okładki
  mieszkań z `MEDIA_ROOT` (D25).
- R1.4 `manage.py check --deploy` na prawdziwym `backend/.env` przed migracją: błąd konfiguracji
  (DEBUG, SITE_URL, hosty, placeholdery z szablonu, nadawca maili) zatrzymuje deploy, stara wersja
  działa dalej.
- R1.5 Nieobsłużony wyjątek (500) zostawia traceback w logu usługi (journald).

## R2. Serwer i deploy

- R2.1 `./deploy.sh <środowisko>` z komputera dewelopera: bramka jakości lokalnie, build frontendu
  lokalnie, wysyłka źródeł, venv z `requirements-lock.txt` (sumy SHA-256), `check --deploy`,
  `migrate`, `collectstatic`, restart gunicorna (usługa systemd), smoke test.
- R2.2 Zadania okresowe (§6): `send_reminders` (zaległe wpłaty i serwis codziennie, sprzątanie w
  niedzielę 18:00 i o 08:00 dnia zadania) i `clearsessions`.
- R2.3 Kopia bazy `pg_dump` raz dziennie, retencja 30 dni, test odtworzenia
  (`restore_check.sh`), alert do właściciela przy nieudanej kopii.
- R2.4 Smoke test po restarcie, tylko odczyt: strona i skrypt z manifestu, API, ciasteczko CSRF,
  statyka, SMTP (logowanie bez wysyłki), HTTPS pod `SITE_URL`.
- R2.5 Lista jednorazowych kroków roota na VPS (użytkownik aplikacji, linger, baza i użytkownik
  PostgreSQL, klient `pg_dump`, domena i proxy) w README.

## R3. Testy E2E i akceptacja

- R3.1 Smoke-testy E2E przepływu Owner i Participant (zakres: W4 w `design.md`).
- R3.2 Grudzień 2026 dodany ręcznie przez UI jako test akceptacyjny (§9: seed kończy się na
  listopadzie): okres, odczyty, pozycje, publikacja; lokatorzy widzą rachunek, QR i PDF; suma
  udziałów == Brutto.
- R3.3 Pełna bramka (backend na PostgreSQL + frontend) i review przed pierwszym deployem.

## R4. Dokumentacja

- R4.1 README: deploy, kroki na serwerze, kopie i ich test, logi.
- R4.2 Steering `tech.md` / `structure.md` zgodne ze stanem po etapie.
