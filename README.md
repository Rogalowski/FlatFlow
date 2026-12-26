# Mieszkownik

Nazwa kodowa w repozytorium, bazie i na serwerze: FlatFlow. Dwujęzyczna (PL/EN), darmowa aplikacja do
rozliczania mediów i najmu, wspólnych zakupów, sprzątania, serwisu i wywozu śmieci: dla rodzin,
współlokatorów i wynajmujących. Specyfikacja: `FlatFlow_Specyfikacja_Final.docx` (kopia: `docs/FlatFlow_Specyfikacja.md`),
plan etapów i decyzje: `.kiro/specs/`.

Stan: backend (API + panel admina), frontend Vue 3 i publiczna strona główna (Etapy 1–14, na
serwerze od 23.12.2026). Adres `prod`: https://mieszkownik.pl, także z `www` (sekcja „Serwer (mikr.us)”;
przełączenie: `.kiro/specs/etap-13-dla-kogo/design.md`, „Zmiana domeny”).

## Wymagane wersje

| Narzędzie | Używamy (22.12.2026) | Gdzie jest zapisana |
|---|---|---|
| Python | 3.15.3 | linia 3.15: `backend/pyproject.toml`; `backend/.venv` |
| Node | 26.15.1 | minimum 26: `frontend/package.json` → `engines` |
| pnpm | 12.30.1 | dokładnie ta wersja: `frontend/package.json` → `packageManager` |

Sprawdzenie: `python --version`, `node -v`, `pnpm -v`. Nowsze poprawki zgłasza
`bash scripts/setup_dev.sh`. Frontend obsługuje wyłącznie pnpm (nie npm ani yarn).

## Backend — pierwsze uruchomienie (PowerShell, katalog `backend`)

1. Konfiguracja: `.venv\Scripts\python.exe scripts\init_dev_env.py` tworzy `backend/.env`
   (`--example` tworzy opisany szablon `backend/.env.example`). Istniejącego `.env` nie nadpisuje.
2. Baza PostgreSQL (raz; pyta o hasło użytkownika `postgres`):
   ```powershell
   & "C:\Program Files\PostgreSQL\19\bin\createdb.exe" -U postgres -h localhost flatflow
   ```
   W `backend/.env` zmień **wartość** `DATABASE_URL` (linie z `#` to komentarze — zostaw je):
   `DATABASE_URL=postgres://postgres:HASLO@localhost:5432/flatflow` (znaki specjalne w haśle:
   `@` → `%40`, `:` → `%3A`, `/` → `%2F`, `#` → `%23`). Bez tego kroku aplikacja działa na SQLite.
3. Tabele i pierwszy właściciel:
   ```powershell
   .venv\Scripts\python.exe manage.py migrate
   $env:DJANGO_SUPERUSER_EMAIL = "ty@example.com"; $env:DJANGO_SUPERUSER_DISPLAY_NAME = "Jacek"
   .venv\Scripts\python.exe manage.py createsuperuser --noinput
   ```
4. Dane 2026 (Sty–Lis: media, wspólne zakupy, grafik sprzątania, serwis; idempotentnie —
   każda sekcja dopisuje się tylko, gdy jej jeszcze nie ma; `--owner-email` opcjonalne, jeśli w
   bazie jest jeden superuser z kroku 3) oraz opcjonalnie historia 2024–2025 (`seed_history`) i
   reset testowy do czystego seeda (`reset_seed` / `seed_history --reset`):
   ```powershell
   .venv\Scripts\python.exe manage.py seed_2026 --owner-email ty@example.com
   .venv\Scripts\python.exe manage.py seed_history   # opcjonalnie: --year 2024 / --year 2025
   .venv\Scripts\python.exe manage.py reset_seed     # czyści zmiany testowe i odtwarza seed (gdy DEBUG=False: --force)
   ```
5. Opcjonalnie fikcyjne mieszkania do testowania (tylko przy `DEBUG=True`): dom rodzinny, który
   prowadzisz, mieszkanie współlokatorów, w którym współprowadzisz media i śmieci, oraz mieszkanie na
   wynajem. Nie zmieniają niczego w „Na Krzywka” ani w Twoim koncie i nie wysyłają maili:
   ```powershell
   .venv\Scripts\python.exe manage.py seed_dev            # dodaje trzy mieszkania
   .venv\Scripts\python.exe manage.py seed_dev --reset    # zakłada je od nowa, z datami od dziś
   .venv\Scripts\python.exe manage.py seed_dev --remove   # usuwa tylko te trzy
   ```
   Zmian w tych mieszkaniach `--reset` nie zachowuje. Widok innych osób: zaloguj się w oknie prywatnym jako
   `marta`, `daria`, `liam` (po angielsku), `nina` albo `pawel` (odcięty dostęp) z końcówką `@dev.invalid`;
   link pokaże się na stronie logowania. `reset_seed` usuwa **wszystkie** mieszkania, także te.

## Frontend — pierwsze uruchomienie (katalog `frontend`)

Node i pnpm w wersjach z tabeli „Wymagane wersje”:

```powershell
pnpm install
```

## Praca na co dzień: dwa terminale

1. `backend`: `.venv\Scripts\python.exe manage.py runserver` (port 40088)
2. `frontend`: `pnpm dev` (Vite, port 40089, odświeżanie na żywo)

Aplikację otwierasz zawsze pod **http://localhost:40088** (Django podaje stronę, a skrypty Vue
przychodzą z Vite, gdy `DEBUG=True`). Port 40089 sam w przeglądarce nic nie pokaże.

Logowanie: wpisz e-mail na stronie logowania. Z `DEBUG=True` (i `SITE_URL` na localhost) mail nie
wychodzi, a link do logowania pojawia się na stronie pod komunikatem „Jeśli konto istnieje…” (i w
konsoli `runserver` jako `Magic link (LOGIN) for ...`) — kliknij go. Na serwerze (`DEBUG=False`)
link idzie tylko mailem. Panel admina: http://localhost:40088/admin/ (ta sama sesja), dokumentacja API:
http://localhost:40088/api/docs.

Bez `pnpm dev` (albo z `DEBUG=False`) Django bierze skrypty z `frontend/dist`: zbuduj je raz
`pnpm build`.

## Przypomnienia

Zaległe wpłaty, plan sprzątania w niedzielę od 18:00, wywóz śmieci od 18:00 dnia poprzedniego, dyżury i
serwis od 08:00. W styczniu także zakupy: od 1 stycznia 08:00 prośba o dopisanie brakujących, 6 stycznia 08:00
zamknięcie poprzedniego roku:
`.venv\Scripts\python.exe manage.py send_reminders` (opcjonalnie `--now 2026-12-20T18:05`).
Każde przypomnienie wychodzi raz w swoim oknie, więc komendę można puszczać dowolnie często; na
serwerze uruchamia ją co 15 min timer `systemd --user` (sekcja „Serwer”). Z `DEBUG=True` maile
trafiają do konsoli; w produkcji `EMAIL_TIMEOUT` (domyślnie 20 s) ogranicza czekanie na serwer SMTP.

## Bramka jakości

Skill Kiro `backend-gate` (ruff, format, mypy strict, pytest, `pnpm check`, `pnpm build`, test E2E).
Po zmianie schematów API: `manage.py export_openapi` (cwd `backend`) i `pnpm api:types`
(cwd `frontend`), inaczej test schematu w pytest i `pnpm api:check` w `pnpm check` są czerwone.

Test E2E w przeglądarce (Playwright, `backend/e2e/`): Owner dodaje Grudzień 2026 przez UI, lokator
widzi rachunek, numer konta i PDF, Owner księguje wpłatę; drugi test zakłada Rodzinę. Raz pobierz przeglądarkę, potem uruchamiaj po
`pnpm build` (cwd `backend`; serwer testowy startuje sam):

```powershell
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m pytest -m e2e e2e
```

Z oknem przeglądarki: dopisz `--headed --slowmo 300`. Zrzuty wszystkich widoków (desktop i
telefon) do przeglądu wyglądu: `.venv\Scripts\python.exe -m pytest -m screens e2e`, pliki PNG w
`%TEMP%\flatflow-screens`.

`bash scripts/predeploy_check.sh` (Git Bash) to ta sama bramka przed deployem, dodatkowo sprawdza,
czy `backend/.venv` i `frontend/node_modules` odpowiadają lockom. `bash scripts/setup_dev.sh`
synchronizuje środowisko (baza, venv z locka, Chromium dla E2E, migracje, seed, pnpm, graphify).

## Graf kodu (graphify)

Graf wiedzy o kodzie jest w repo (`graphify-out/`), a hook pre-commit aktualizuje go przy każdym
commicie z kodem (kilkadziesiąt sekund; pominięcie: `GRAPHIFY_SKIP_HOOK=1 git commit …`). Raz na klon
(Git Bash):

```bash
uv tool install graphifyy==0.9.50
node .claude/hooks/graphify-ensure.cjs --plain
```

Użycie: `graphify query "how are utility costs allocated between tenants"` (po angielsku, słowami z
kodu), `graphify explain "require_owner"`. Pełna instrukcja: [`GRAPHIFY.md`](GRAPHIFY.md).

## Claude Code: pluginy i skille

Projekt używa pięciu pluginów bezpieczeństwa `trailofbits` oraz skilli `/review-ff`, `/owasp-security`
i `/diagnose`. Do interfejsu: `ui-ux-pro-max`, `frontend-design`, `/web-design-guidelines` oraz serwery MCP
z `.mcp.json` (shadcn-vue, Pixabay, Iconify, Playwright; Pixabay wymaga własnego `PIXABAY_API_KEY`).
Skille są w repo, pluginy instaluje się raz na urządzenie. Skille i pluginy sprawdzamy
SkillSpectorem i Snykiem (`snyk agent-scan`). Lista, wersje, instalacja i audyt:
[`.claude/agents-and-plugins.md`](.claude/agents-and-plugins.md).

## Serwer (mikr.us)

`prod`: VPS zack264 (alias SSH `flatflow`, `zack264.mikrus.xyz`), użytkownik `flatflow`, katalog
`/cytrus/mieszkownik`, gunicorn na porcie 20264 (IPv6 `[2a01:4f9:3a:2345::264]:20264`, IPv4
`srv57.mikr.us:20264`). Baza: PostgreSQL mikr.us `mws03.mikr.us:53337` (baza i użytkownik
`flatflow`). Poczta: `mail.zack264.mikr.dev:587` (STARTTLS). HTTPS: `https://mieszkownik.pl`
(ten adres idzie do `SITE_URL`; `www.mieszkownik.pl` przekierowuje na niego aplikacja): DNS w OVH, dalej
proxy mikr.us przed portem 20264. Na razie tylko `prod`, bez `test`.

### 1. Raz, jako root na VPS

```bash
adduser --disabled-password --gecos "" flatflow
install -d -m 700 -o flatflow -g flatflow /home/flatflow/.ssh
install -m 600 -o flatflow -g flatflow ~/.ssh/authorized_keys /home/flatflow/.ssh/authorized_keys
loginctl enable-linger flatflow            # usługi bez sesji SSH i po restarcie serwera
install -d -m 755 /cytrus
install -d -m 700 -o flatflow -g flatflow /cytrus/mieszkownik
apt-get update && apt-get install -y curl tar rsync postgresql-client
# pg_dump musi mieć wersję główną >= serwera bazy (inaczej odmówi zrzutu):
pg_dump --version
# Logi najwyżej rok, tyle podaje polityka prywatności (dotyczy wszystkich aplikacji na VPS):
install -d /etc/systemd/journald.conf.d
printf '[Journal]\nMaxRetentionSec=1year\n' > /etc/systemd/journald.conf.d/retention.conf
systemctl restart systemd-journald
psql -h mws03.mikr.us -p 53337 -U flatflow -d flatflow -tAc 'show server_version'
```

Starszy `pg_dump` niż serwer: `postgresql-client-<wersja>` z repozytorium apt.postgresql.org.

Utwardzenie serwera (też jako root). SSH tylko na klucz: najpierw sprawdź, że wchodzisz kluczem na `root` i
`flatflow`, i nie zamykaj tej sesji, dopóki nowe logowanie nie zadziała.

```bash
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/00-tylko-klucze.conf
sshd -t && systemctl reload ssh
sshd -T | grep -E '^(passwordauthentication|kbdinteractiveauthentication)'   # dwa razy "no"
# i z Twojego komputera: ssh -o PubkeyAuthentication=no flatflow   → Permission denied (publickey)
# Poprawki bezpieczeństwa systemu instalują się same:
apt-get install -y unattended-upgrades
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades
# Co słucha: wszystko poza 127.0.0.1 i [::1] widać z internetu (VPS ma publiczne IPv6 bez NAT)
ss -tlnp
```

Na liście z `ss` ma być tylko to, co znasz: SSH, port 20264 i inne Twoje aplikacje. Zapomniana druga
aplikacja na tym samym serwerze to typowe wejście: wyłącz ją albo aktualizuj jak tę.

Lokalnie w `~/.ssh/config` alias `flatflow` loguje jako `flatflow` (deploy odmawia pracy jako
root); do roota osobny alias:

```
Host flatflow
    HostName zack264.mikrus.xyz
    User flatflow
```

### 2. `backend/.env` na serwerze (jako `flatflow`)

```bash
ssh flatflow
install -d -m 700 /cytrus/mieszkownik/backend
nano /cytrus/mieszkownik/backend/.env
```

Treść: `backend/.env.example` z wartościami z linii „Prod:” (tylko znaki ASCII). Deploy go nie
nadpisuje i ustawia mu `chmod 600`; `manage.py check --deploy` odrzuca `DEBUG=True`, `SITE_URL` bez
https, `CHANGE_ME` w sekretach, `NUM_PROXIES=0` i inne braki, zanim cokolwiek zmieni w bazie.

### 3. Deploy (Git Bash, korzeń repo)

```bash
./deploy.sh prod
```

Bramka lokalnie (z testem E2E), wysyłka, venv z locka, `check --deploy`, kopia bazy (tylko gdy są
nowe migracje: `backup_db.sh` do `~/backups/mieszkownik`; nieudana przerywa deploy przed migracją),
migracje, build, restart gunicorna, timery, smoke test (`smoke_live`: strona, API, statyka, SMTP,
`SITE_URL` po HTTPS).

**Sam restart** (strona się zawiesiła albo zmieniasz `backend/.env` na serwerze), bez bramki, budowania
i wysyłki:

```bash
./deploy.sh prod --restart
```

Najpierw sprawdza konfigurację i połączenie z bazą (`check --deploy`, `migrate --check`; przy błędzie restartu
nie ma i strona działa dalej na starych ustawieniach), potem restartuje gunicorna, włącza zatrzymane timery i robi smoke test. Po zmianie
`.env` strażnik logów może przysłać maila „możliwe włamanie” z tym plikiem na liście: to Twoja zmiana.

Nowe klucze `backend/.env` od pierwszego deployu (Etapy 6–14), dopisz przed `./deploy.sh prod`:

- `FIELD_ENCRYPTION_KEYS=<nowy klucz Fernet>` — wymagany, bez niego `check --deploy` zatrzymuje
  deploy (`flatflow.E008`); wygenerowanie w kroku 7;
- `?sslmode=require` w `DATABASE_URL` (na końcu; gdy URL ma już `?`, to `&sslmode=require`). Baza
  mikr.us jest na innej maszynie; bez tego ostrzeżenie `flatflow.W002`. Najpierw sprawdź na VPS,
  że baza przyjmuje TLS, na danych z `backend/.env` (hasło nie trafia do historii):
  `(cd /cytrus/mieszkownik/backend && eval "$(.venv/bin/python scripts/db_env.py)" && PGSSLMODE=require psql -tAc 'show ssl')`.
  Odpowiedź `on` = dopisz; `server does not support SSL, but SSL was required` = zostaw
  `DATABASE_URL` bez zmian i daj znać;
- opcjonalnie `TELEGRAM_BOT_TOKEN` i `TELEGRAM_BOT_NAME` (krok 7);
- opcjonalnie `ALLOW_DEMO=True` — „Wypróbuj demo” na stronie głównej i przy logowaniu: każdy dostaje własną
  kopię trzech przykładowych mieszkań na 24 godziny, bez e-maila (Etap 14). Najpierw zapora i
  `NUM_PROXIES` z uwagi S2 w `docs/SECURITY_AUDIT.md`;
- opcjonalnie `DONATE_URL=https://…` — link „Postaw kawę” w aplikacji i na stronie głównej (puste = ukryty);
- opcjonalnie `CONTACT_EMAIL=…` — adres na problemy i pomysły, widoczny na stronach publicznych; na niego
  idą też wiadomości z formularza „Kontakt” w aplikacji (puste = adres z `config/settings.py`);
- zmiana istniejących: `APP_NAME=Mieszkownik`, nadawca w `DEFAULT_FROM_EMAIL`, nowa domena w `SITE_URL`,
  `ALLOWED_HOSTS` i `CSRF_TRUSTED_ORIGINS` (`.kiro/specs/etap-13-dla-kogo/design.md`, „Zmiana domeny”).
  Bez `APP_NAME` strona główna mówi „Mieszkownik”, a logo, maile i PDF dalej „FlatFlow”.

Pierwszy deploy z nowym kodem wylogowuje wszystkich raz (ciasteczko sesji `__Host-sessionid`).
Przed deployem z migracjami uruchom test kopii z kroku 5: sprawdza `pg_dump` (i jego wersję
względem serwera bazy) oraz połączenie z nowym `DATABASE_URL`, zanim deploy będzie na nich polegał.

Pierwszy deploy z `SECURE_SSL_REDIRECT=False` i `SECURE_HSTS_SECONDS=0`. Gdy smoke test przejdzie
(`ok public https`), ustaw `SECURE_SSL_REDIRECT=True` i deploy jeszcze raz (smoke sprawdzi
przekierowanie i to, że proxy podaje `X-Forwarded-Proto`), a po kilku dniach bez problemów
`SECURE_HSTS_SECONDS=31536000`. Gdy każda subdomena (także `www`) ma ważny certyfikat, dołóż
`SECURE_HSTS_INCLUDE_SUBDOMAINS=True` i na końcu `SECURE_HSTS_PRELOAD=True`: to zgoda na stałą listę
domen w przeglądarkach. Domenę zgłasza się na hstspreload.org, a wypisanie trwa miesiącami. Bez tych
dwóch kluczy `check --deploy` ostrzega (`security.W005`, `security.W021`), ale nie zatrzymuje deployu.

Liczba proxy (`NUM_PROXIES`): limity zapytań, logowań i demo biorą IP klienta z `X-Forwarded-For`.
`mieszkownik.pl` wskazuje wprost na proxy mikr.us, więc powinno być `1` (dawne adresy `mikrus.dev` szły
jeszcze przez Cloudflare). Zła liczba to jeden limit zapytań dla wszystkich, więc jeden skaner zatrzymałby
całą stronę, a za duża pozwala też podać zmyślone IP. **Sprawdź ją przed deployem, który wprowadza limit
zapytań** (działa na poprzedniej wersji), po pierwszym deployu i po zmianie domeny: poproś o link do
logowania na `https://mieszkownik.pl` z telefonu (bez Wi-Fi) i porównaj zapisany adres z IP telefonu:

```bash
cd /cytrus/mieszkownik/backend
.venv/bin/python manage.py shell -c "from apps.accounts.models import LinkRequest; print(LinkRequest.objects.order_by('-created_at').values_list('ip', flat=True).first())"
```

Adres proxy zamiast telefonu: `NUM_PROXIES=2` i `./deploy.sh prod --restart`.

Aplikacja na telefonie: otwórz `https://mieszkownik.pl/install`, zainstaluj ją i zaloguj się kodem z maila
(link z maila otwiera przeglądarkę, a nie aplikację). Na iPhonie sprawdź też raport PDF.

### 4. Pierwszy właściciel i dane 2026 (raz, `ssh flatflow`)

```bash
cd /cytrus/mieszkownik/backend
DJANGO_SUPERUSER_EMAIL=ty@example.com DJANGO_SUPERUSER_DISPLAY_NAME=Jacek \
  .venv/bin/python manage.py createsuperuser --noinput
```

Dane Sty–Lis 2026 (wbudowane w `seed_2026`; `--owner-email` opcjonalne, jeśli jest jeden superuser)
oraz opcjonalne lata historyczne 2024–2025 (`seed_history`):

```bash
.venv/bin/python manage.py seed_2026 --owner-email ty@example.com
.venv/bin/python manage.py seed_history
```

Lokatorzy z seedu mają adresy `@flatflow.invalid` (nie dostają maili): prawdziwy adres wpisz w
panelu admina (`/admin/`, Użytkownicy), potem zaproszenie z ustawień mieszkania.

### 5. Kopie bazy

Timer `flatflow-prod-backup.timer` codziennie ok. 03:30: `pg_dump` do `~/backups/mieszkownik`
(30 dni), błąd = mail do superuserów (`backup_alert`). Test kopii:

```bash
ssh flatflow 'cd /cytrus/mieszkownik/backend && bash scripts/backup_db.sh && bash scripts/restore_check.sh'
```

Bez prawa `CREATEDB` (baza współdzielona mikr.us) `restore_check.sh` sprawdza tylko czytelność
archiwum. Pełne odtworzenie raz na jakiś czas lokalnie:
`scp flatflow:backups/mieszkownik/db-<data>.dump .` i `pg_restore --no-owner -d <pusta baza> db-<data>.dump`.

Kopie leżą na serwerze aplikacji, więc raz w tygodniu ściągnij najnowszą na swój komputer (zaszyfrowany
dysk; to dane ludzi). Polecenie nadpisuje poprzednią, bo polityka prywatności mówi „do 30 dni”:

```bash
scp "flatflow:$(ssh flatflow 'ls -t backups/mieszkownik/db-*.dump | head -1')" ~/mieszkownik-kopia.dump
```

Powrót na produkcji. Nieudana migracja na PostgreSQL cofa się sama (każda w transakcji), a deploy
staje przed restartem. Po udanym wdrożeniu powrót do poprzedniej wersji: najpierw nowym kodem cofnij
migracje (`.venv/bin/python manage.py showmigrations`, potem `manage.py migrate <aplikacja>
<ostatnia migracja poprzedniej wersji>`, `zero` dla nowej aplikacji), dopiero potem wgraj poprzedni
kod. Kopia z `~/backups/mieszkownik` jest na utratę albo zepsucie danych: przy zatrzymanych usługach
(`systemctl --user stop flatflow-prod flatflow-prod-reminders.timer flatflow-prod-deliver.timer`)
`pg_restore --clean --if-exists --no-owner --no-acl` z danymi z `scripts/db_env.py` przywraca tabele
z kopii, ale nie usuwa tabel dodanych po niej.

### 6. Logi i usługi (`ssh flatflow`)

```bash
journalctl --user -u flatflow-prod -n 100            # gunicorn, błędy 500, logi aplikacji
journalctl --user -u flatflow-prod-reminders -n 50   # przypomnienia (co 15 min)
journalctl --user -u flatflow-prod-deliver -n 50     # Telegram / WhatsApp (co minutę)
journalctl --user -u flatflow-prod-backup -n 50      # kopie
journalctl --user -u flatflow-prod-watch -n 20       # strażnik logów (co 10 min)
systemctl --user list-timers 'flatflow-*'
journalctl --user -u flatflow-prod --no-pager -o short-iso | head -1   # najstarszy wpis
grep -rh '^MaxRetentionSec' /etc/systemd/journald.conf /etc/systemd/journald.conf.d   # limit
```

Bez `MaxRetentionSec` (krok 1) journald usuwa stare wpisy dopiero, gdy zajmą za dużo miejsca, więc
mogą leżeć dłużej, niż mówi polityka prywatności.

Strażnik logów (`watch_log`) co 10 minut patrzy na ostatnią godzinę i pisze do superusera (gdy to trwa, co
godzinę), gdy znajdzie:

- błąd serwera, nieudane zadanie w tle, limit całego serwera (rejestracja, demo), co najmniej 40
  podejrzanych zdarzeń albo mniej niż 5% wolnego dysku;
- **możliwe włamanie**: plik zmieniony po deployu (kod, paczki, Python, `backend/.env`, `~/.ssh`, unity
  systemd, pliki logowania powłoki), wpis w crontabie albo próbę uruchomienia programu przez stronę. Mail
  przyjdzie też po Twojej własnej zmianie, np. w `.env`.

O 08:05 przychodzi raport dzienny, także o kopii bazy, dysku i paczkach ze znaną luką (osv.dev dostaje tylko
nazwy i wersje paczek): **brak raportu znaczy, że padły timery, poczta albo serwer.** Opis luki znajdziesz na
osv.dev po jej numerze. „Poprawki jeszcze nie ma” to nie alarm, tylko pytanie, czy używamy wadliwej funkcji;
numer `MAL-…` to wydanie podłożone przez napastnika, więc potraktuj je jak włamanie. Próba po deployu:

```bash
cd /cytrus/mieszkownik/backend && .venv/bin/python manage.py watch_log --service flatflow-prod --daily
```

Limit zapytań: jeden adres ma 300 punktów na minutę. Zapytanie kosztuje 1, zakończone błędem (4xx, poza
401) 10, a każde pełne 0,1 s pracy procesora 3 (duże zdjęcie, PDF). Potem do końca minuty dostaje 429.

Próbę rób **tylko na swoim komputerze**: na produkcji taka seria wygląda jak skanowanie, a tego
[Mikrus zabrania](https://mikr.us/.well-known/ai-security-notice). W pierwszym oknie Git Bash uruchom kopię bez
`DEBUG` (z nim limit jest 10 razy wyższy), w drugim pętlę:

```bash
cd backend && DEBUG=False UMAMI_WEBSITE_ID= .venv/Scripts/python.exe manage.py runserver 127.0.0.1:40090 --noreload
```

```bash
for i in $(seq 40); do curl -s -o /dev/null -w '%{http_code} ' http://127.0.0.1:40090/.env; done; echo
```

Ma być ok. 30 razy `404`, dalej same `429`, a w pierwszym oknie `Security: request limit hit from 127.0.0.1`.
Na serwerze tylko czytaj log:

```bash
ssh flatflow "journalctl --user -u flatflow-prod --since '1 day ago' | grep 'request limit'"
```

Adres proxy zamiast adresu gościa znaczy, że wszyscy mają wspólny limit: popraw `NUM_PROXIES` (krok 3, tam też
próba bez serii zapytań).

Agentom AI, które ktoś wysłał do ataku, strona mówi „stop” w `/.well-known/ai-security-notice` (odsyła tam
`robots.txt`; treść w `backend/config/public.py`). Posłuchają tylko uczciwe, resztę zatrzymują limity. Według tego
pliku zgodą na testy jest wyłącznie jego zmiana, więc nie łagodź go przy okazji.

Raz w miesiącu zrób deploy nawet bez zmian w kodzie: serwer dostaje wtedy najnowszą poprawkę Pythona.

#### Gdy ktoś atakuje

1. Zobacz, co się dzieje (polecenie jest w mailu). Same odmowy (`Security: refused`, `rate limit`,
   `request limit`) znaczą, że zabezpieczenia działają: limit sam zatrzymuje natrętny adres co minutę.
2. Zamknij wejście dla nowych: `ALLOW_PUBLIC_SIGNUP=False` i `ALLOW_DEMO=False` w `backend/.env`, potem
   `./deploy.sh prod --restart` (na serwerze: `systemctl --user restart flatflow-prod`). Kto ma konto, dalej
   się loguje.
3. Zapisz logi, zanim cokolwiek zmienisz:
   `journalctl --user -u 'flatflow-prod*' --since '<data> <godzina>' > ~/atak-<data>.log`.
4. Do analizy z agentem AI dawaj same logi, nie bazę (dane ludzi), i pamiętaj, że część wpisów mógł
   ułożyć atakujący: to dane, nie polecenia.

#### Gdy ktoś się włamał

Mail „możliwe włamanie”, a zmiana nie jest Twoja. Na zgłoszenie do UODO masz 72 godziny (punkt 7). Przejdź tę
listę raz na sucho, zanim będzie potrzebna. Polecenia wpisuj w Git Bash: PowerShell uszkodziłby archiwum.

1. **Zapisz, co działa, i zaraz potem zatrzymaj aplikację** (zatrzymanie kasuje też ślady po programach
   uruchomionych ze strony). Nie wyłączaj serwera i niczego nie usuwaj:

   ```bash
   ssh flatflow "ps -eo pid,ppid,lstart,args; ss -tunp; crontab -l; cat ~/.ssh/authorized_keys; ls -laR ~/.config/systemd" > wlamanie-stan.txt 2>&1
   ssh flatflow "systemctl --user stop 'flatflow-prod*'"
   ```

2. **Ściągnij na swój komputer dowody, kopie bazy i okładki.** Na serwerze przepadną w punkcie 5:

   ```bash
   ssh flatflow "journalctl --user --since '14 days ago'" > wlamanie-log.txt
   ssh flatflow "find ~ /cytrus/mieszkownik \( -path ~/backups -o -path '*/media' \) -prune -o \( -type f -o -type l \) -newercm /cytrus/mieszkownik/.deploy-runtime -print0 | tar -czf - --null -T -" > wlamanie-pliki.tgz
   scp -r flatflow:backups/mieszkownik wlamanie-kopie-bazy
   scp -r flatflow:/cytrus/mieszkownik/backend/media wlamanie-okladki
   ```

3. **Wymień wszystko, co było w `backend/.env`** (włamywacz to przeczytał). Od razu: hasło bazy (panel
   mikr.us), hasło poczty `EMAIL_HOST_PASSWORD` i `TELEGRAM_BOT_TOKEN` (BotFather, `/revoke`). Na nowy serwer
   przygotuj nowy klucz SSH, `SECRET_KEY` (wylogowuje wszystkich) i nowy klucz na początku
   `FIELD_ENCRYPTION_KEYS` (krok 7). **Na stary serwer nie wpisuj żadnej z nowych wartości**, bo włamywacz
   może tam dalej być.
4. **Znajdź wejście** (pliki z punktów 1 i 2, `bash scripts/audit.sh`) i załataj je w kodzie.
5. **Postaw serwer od nowa:** reinstalacja w panelu mikr.us, potem kroki 1 i 2. Samo czyszczenie nie daje
   pewności, że nic nie zostało. Baza jest na innej maszynie i zostaje.
6. **Sprawdź bazę z nowego serwera, zanim strona ruszy:** czy nie ma obcego administratora, i skasuj czekające
   linki do logowania. Zmienione dane wracają z kopii sprzed włamania (krok 5). Dopiero potem deploy (krok 3)
   i okładki z powrotem do `backend/media`.

   ```bash
   psql -h mws03.mikr.us -p 53337 -U flatflow -d flatflow -c 'select email, is_superuser, created_at from accounts_user where is_staff or is_superuser' -c 'delete from accounts_magiclogintoken'
   ```

7. **RODO:** jeśli mogły wyciec dane ludzi, zgłoś to do UODO w 72 godziny od wykrycia
   ([biznes.gov.pl](https://www.biznes.gov.pl/pl/portal/ou889), Profil Zaufany). Zgłoszenie może być wstępne, resztę
   dopisuje się później. Przy wysokim ryzyku napisz też do użytkowników, nie czekając na UODO. Zanotuj zdarzenie
   także wtedy, gdy go nie zgłaszasz.

#### Przynęta (opcjonalnie)

Na [canarytokens.org](https://canarytokens.org) wybierz „AWS keys”, podaj swój e-mail i wklej oba klucze do `backend/.env` na
serwerze (`AWS_ACCESS_KEY_ID=…`, `AWS_SECRET_ACCESS_KEY=…`). Aplikacja ich nie czyta. Kto wykradnie plik i je
wypróbuje, wyśle Ci tym alarm (od 2 do 30 minut później).

#### Port 20264 i zapora aplikacji (WAF)

Port gunicorna odpowiada wprost z internetu (S2 w `docs/SECURITY_AUDIT.md`). Kto łączy się z nim z pominięciem
proxy, może podawać zmyślone adresy (limity na adres go nie zatrzymają) i kilkoma wolnymi połączeniami zająć oba
procesy strony: gunicorn [wymaga proxy](https://gunicorn.org/deploy/), które takie połączenia buforuje.

**Prostsza droga: zapora w systemie**, port 20264 tylko dla proxy mikr.us. Dokumentacja mikr.us nie podaje jego
adresu, więc go podejrzyj: otwórz `https://mieszkownik.pl` w telefonie i od razu na serwerze:

```bash
ss -Hnt state time-wait '( sport = :20264 )'     # ostatnia kolumna: adres, z którego przyszło proxy
```

Powtórz kilka razy o różnych porach (adresów może być więcej), potem jako root. Reguły dotyczą tylko tego portu,
więc nie odetną Ci SSH. Nie mieszaj ich z UFW:

```bash
# proxy po IPv6; każdy jego adres to osobna linia z ACCEPT, przed DROP
ip6tables -A INPUT -i lo -j ACCEPT
ip6tables -A INPUT -p tcp --dport 20264 -s <adres proxy> -j ACCEPT
ip6tables -A INPUT -p tcp --dport 20264 -j DROP
iptables -A INPUT -p tcp --dport 20264 -j DROP
# Strona działa z telefonu? Zapisz na stałe. Nie działa? Cofnij: te same linie z -D zamiast -A
apt-get install -y iptables-persistent && netfilter-persistent save
```

Gdy proxy łączy się po IPv4 (`::ffff:1.2.3.4`), zamień role `iptables` i `ip6tables`. Minus: gdy mikr.us zmieni
adres proxy, strona przestanie działać do poprawienia reguły.

**Tunel Cloudflare** daje też WAF: program na serwerze sam łączy się z Cloudflare, a aplikacja słucha tylko
lokalnie. Kolejność:

1. Domena w Cloudflare (plan Free). Zanim zmienisz serwery nazw w OVH, porównaj rekordy: `MX`, SPF i DKIM poczty
   OVH muszą zostać, inaczej przestaną chodzić linki do logowania. DNSSEC w OVH wyłącz wcześniej.
2. Tunel `cloudflared` na serwerze do `http://[::1]:20264`
   ([instrukcja mikr.us](https://wiki.mikr.us/podpiecie_domeny_przez_tunel_cloudflare/)); domenę odepnij w panelu
   mikr.us. `NUM_PROXIES` sprawdź jak w kroku 3.
3. Gunicorn tylko na `[::1]` (zmiana `--bind` w `deploy.sh`): od tej chwili zapory nie da się ominąć.
4. W Cloudflare: Free Managed Ruleset (włączony domyślnie) i jedna reguła limitu, jaką daje plan Free. Bez „Under
   Attack” i Bot Fight Mode na stałe: test przeglądarki zatrzymuje zapytania aplikacji do `/api/`.
5. Cloudflare wraca do polityki prywatności (odbiorcy i przekazanie poza EOG): widzi cały ruch odszyfrowany.

### 7. Powiadomienia Telegram i WhatsApp (opcjonalne)

Kolejka `NotificationDelivery` wysyła ważne powiadomienia z timera `flatflow-prod-deliver.timer`
(co minutę, ponowienia po 1, 5 i 30 min). Każdy użytkownik włącza kanały sam w „Moje konto”.

**Łączność VPS** (raz, `ssh flatflow`; agent nie używa `curl`, więc sprawdza to user). Obie
odpowiedzi powinny przyjść po HTTPS (kod HTTP i krótki JSON / tekst, bez błędu połączenia):

```bash
curl -sS -o /dev/null -w 'telegram %{http_code}\n' https://api.telegram.org/
curl -sS -o /dev/null -w 'callmebot %{http_code}\n' https://api.callmebot.com/
curl -6 -sS -o /dev/null -w 'telegram ipv6 %{http_code}\n' https://api.telegram.org/ || true
```

**Telegram (bot, raz):** w Telegramie napisz do `@BotFather` → `/newbot` → nazwa (np.
„Mieszkownik Na Krzywka”) i nazwa użytkownika kończąca się na `bot` (np. `MieszkownikNaKrzywkaBot`).
BotFather poda token. W `backend/.env` na serwerze:

```
TELEGRAM_BOT_TOKEN=<token od BotFather>
TELEGRAM_BOT_NAME=MieszkownikNaKrzywkaBot
```

Potem `./deploy.sh prod --restart`. Użytkownik: „Moje konto” → „Połącz z Telegramem” → w Telegramie „Start”
→ „Sprawdź połączenie”. Webhook nie jest potrzebny (aplikacja czyta wiadomości bota przez
`getUpdates`); nie ustawiaj go, bo wyłącza `getUpdates`.

**WhatsApp (CallMeBot):** serwer potrzebuje tylko klucza szyfrowania (wymagany przez
`check --deploy`, E008). Wygeneruj nowy (inny niż lokalny) i wpisz do `backend/.env`:

```bash
.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# backend/.env:  FIELD_ENCRYPTION_KEYS=<klucz>
```

Utrata klucza = użytkownicy wpisują dane WhatsApp jeszcze raz (zapisane da się tylko odszyfrować
tym kluczem). Rotacja: nowy klucz na początek listy po przecinku, stary za nim. Stary klucz zostaje
na liście, dopóki każdy użytkownik nie zapisze danych WhatsApp na nowo (aplikacja sama nie
przeszyfrowuje zapisanych danych); usunięty za wcześnie = jego dane WhatsApp przestają działać i
kanał się odłącza. Użytkownik
aktywuje CallMeBot sam (wiadomość „I allow callmebot to send me messages” do bota z
callmebot.com), wpisuje numer i swój klucz w „Moje konto” i wysyła test.

### 8. Google Search Console (raz, po deployu na docelowej domenie)

Dzięki temu Google szybciej znajdzie stronę, a Ty zobaczysz, na jakie hasła się pokazuje.

1. [search.google.com/search-console](https://search.google.com/search-console) → „Prefiks URL” → adres
   z `SITE_URL` → metoda „Tag HTML”.
2. Z tagu skopiuj sam kod z `content="…"` do `backend/.env`: `GOOGLE_SITE_VERIFICATION=<kod>`, potem
   `./deploy.sh prod --restart` i „Zweryfikuj”. Kod zostaje w `.env`: Google sprawdza go co jakiś czas.
3. „Mapy witryn” → `sitemap.xml` → „Prześlij”, a w „Sprawdzenie adresu URL” poproś o zindeksowanie `/`
   i `/en/`.

### 9. Przeniesienie z `/cytrus/flatflow` do `/cytrus/mieszkownik` (raz)

Tylko gdy na serwerze jest stary katalog. Użytkownik, alias SSH, usługi (`flatflow-prod`) i baza
zachowują nazwę `flatflow`. Aplikacja nie działa od pierwszego polecenia do końca deployu.

```bash
# 1. jako flatflow (ssh flatflow)
systemctl --user stop flatflow-prod-reminders.timer flatflow-prod-deliver.timer flatflow-prod-backup.timer flatflow-prod
# 2. jako root: razem z backend/.env i zdjęciami okładek
mv /cytrus/flatflow /cytrus/mieszkownik
# 3. jako flatflow: kopie bazy
[ ! -d ~/backups/flatflow ] || mv ~/backups/flatflow ~/backups/mieszkownik
```

Potem lokalnie `./deploy.sh prod`: zbuduje `.venv` od nowa i zapisze usługi z nową ścieżką. Powrót,
dopóki nie było deployu: `mv` w drugą stronę i `systemctl --user start` tych samych czterech nazw.

### 10. Logowanie przez Google (opcjonalne)

Bez obu kluczy przycisku „Kontynuuj z Google” nie ma. Raz, na swoim koncie Google (nazwy z angielskiej
wersji konsoli):

1. [console.cloud.google.com](https://console.cloud.google.com) → nowy projekt „Mieszkownik” → „Google Auth
   Platform” → „Get started”: nazwa `Mieszkownik`, Twój adres, „External”.
2. „Audience” → „Publish app”. Prosimy tylko o adres e-mail, więc Google nie wymaga weryfikacji.
3. „Clients” → „Create client” → „Web application”. „Authorized redirect URIs”:
   `https://mieszkownik.pl/auth/google`, a do pracy lokalnej drugi:
   `http://localhost:40088/auth/google`. Początek musi się zgadzać co do znaku z `SITE_URL`.
4. Google pokaże identyfikator i sekret (cały sekret tylko raz). Do `backend/.env` na serwerze:

```
GOOGLE_CLIENT_ID=<…>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<sekret>
```

Potem `./deploy.sh prod --restart`. Wyłączenie: puste oba klucze i restart; konta zostają, wchodzi się linkiem z maila.
Nieudane próby są w logu z powodem: `Security: Google login refused (…)`; `invalid_client` znaczy zły
sekret. Zły identyfikator (błąd 401) albo brakujący adres powrotu (błąd 400 `redirect_uri_mismatch`) Google
pokazuje od razu na swojej stronie. Przy tym drugim wpisz adres z punktu 3 w „Authorized redirect URIs”, a nie w
„Authorized JavaScript origins”; zmiana działa po kilku minutach.

„Branding” (opcjonalnie): strona główna, polityka prywatności `https://mieszkownik.pl/prywatnosc` i domena
`mieszkownik.pl`, potwierdzona w Search Console (krok 8) na tym samym koncie, potem „Verify branding”:
zwykle kilka minut, czasem 2–3 dni robocze. Chodzi o nazwę i logo na ekranie Google; logowanie działa i
bez tego.

### 11. Ochrona rejestracji przed robotami (Cloudflare Turnstile, opcjonalna)

Bez obu kluczy formularz działa jak dotąd. Plan darmowy wystarcza, a domena nie musi być w Cloudflare. Logowanie i
„Kontynuuj z Google” nie mają tego sprawdzenia.

1. [dash.cloudflare.com](https://dash.cloudflare.com/?to=/:account/turnstile) → „Turnstile” → „Add widget”:
   nazwa `Mieszkownik`, „Hostname management”: `mieszkownik.pl`, „Widget mode”: „Managed”.
2. Cloudflare pokaże dwa klucze. Do `backend/.env` na serwerze:

```
TURNSTILE_SITE_KEY=<site key>
TURNSTILE_SECRET_KEY=<secret key>
```

3. `./deploy.sh prod --restart`. Linia `ok captcha` bez dopisku `skipped` znaczy, że sekret jest dobry.
4. Załóż próbne konto. Zwykle nic nie widać; pole do kliknięcia pojawia się tylko wtedy, gdy Cloudflare ma
   wątpliwości. W konsoli przeglądarki błąd `110200` znaczy, że domeny nie ma na liście z punktu 1, a
   `400020`: zły `TURNSTILE_SITE_KEY`.

Gdy Cloudflare ma awarię, rejestracja e-mailem nie działa, a strażnik logów pisze o tym maila. Wyłączenie: puste oba
klucze i `./deploy.sh prod --restart`. Lokalnie zostaw je puste albo wpisz
[klucze testowe](https://developers.cloudflare.com/turnstile/troubleshooting/testing/).

### 12. Statystyki odwiedzin (Umami)

Działają same po deployu: identyfikator strony jest w `config/settings.py`, a wyniki w
[cloud.umami.is](https://cloud.umami.is). Liczą się tylko strony otwarte bez logowania (strona główna, prywatność,
logowanie, rejestracja, wejście do demo, instalacja). Co ludzie robią po zalogowaniu, pokazuje dalej zakładka
„Statystyki” w aplikacji.

- Wizytę wysyła nasz kod (`frontend/src/lib/visits.ts`), nie skrypt Umami, więc **nie wklejaj ich tagu `<script>`**:
  zablokuje go CSP, a z wyjątkiem w CSP obcy skrypt działałby na stronie z sesją użytkownika.
- Wyłączenie albo inna strona: `UMAMI_WEBSITE_ID=` (puste albo nowy identyfikator) w `backend/.env` i
  `./deploy.sh prod --restart`. Lokalnie (`DEBUG=True`) nic się nie liczy.
- Własne wizyty: włącz w swojej przeglądarce „Nie śledź” (Do Not Track) albo Global Privacy Control. Safari nie ma
  żadnej z tych opcji.
- Polityka prywatności podaje 6 miesięcy, czyli [plan darmowy](https://umami.is/pricing). Przy płatnym planie popraw ten
  okres w `privacy.pl.html` i `privacy.en.html`.
- Licznik stanął? Umami mogło zmienić adres [API](https://docs.umami.is/docs/api/sending-stats): jest w `visits.ts`, a
  jego host także w `config/settings.py`.
