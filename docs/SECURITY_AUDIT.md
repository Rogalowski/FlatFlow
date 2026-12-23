# FlatFlow — przegląd bezpieczeństwa (OWASP ASVS 5.0 L2, Top 10 2025)

Stan po Etapie 9 (zadanie 30: lista kontrolna; zadanie 35: przegląd `flatflow-review`, dowody i
poprawki; 22.12.2026). Listy wymagań spisane z wiedzy, bez dostępu do sieci (B12, Q): przed
audytem zewnętrznym porównaj z aktualnym https://owasp.org/ASVS i https://owasp.org/Top10.

Status: **OK** spełnione, **Poprawione** w Etapie 9, **Akceptowane** świadome odstępstwo (z
powodem), **N/D** nie dotyczy, **User** do sprawdzenia przez usera na serwerze. Uwagi przeglądu
mają numery S1–S20 (tabela na końcu). Ścieżki względem `backend/`; ścieżka z `/` na początku
jest względem korzenia repo (`/deploy.sh`, `/scripts/audit.sh`).

## ASVS 5.0, poziom 2

| Rozdział | Wymaganie (skrót) | Stan | Dowód | Status |
|---|---|---|---|---|
| V1 Kodowanie | Wyjście kodowane w kontekście (HTML, PDF, maile), brak `v-html` / `eval` | Szablony HTML z autoescape Django; `autoescape off` tylko w szablonach tekstowych maili i powiadomień (`.txt`, wysyłane jako czysty tekst); Vue tylko interpolacja tekstu; każdy tekst PDF przez `p()` z `html.escape` (ReportLab czyta znaczniki) | `apps/core/pdf.py:75`; grep `v-html\|eval(\|new Function` w `/frontend/src` = 0 trafień | OK |
| V1 Kodowanie | Zapytania sparametryzowane (ORM, bez surowego SQL z danymi) | Wyłącznie ORM | grep `.raw(\|.extra(\|cursor()\|RawSQL` w `apps/`, `config/` = 0 trafień | OK |
| V2 Walidacja | Walidacja wejścia po stronie serwera (typy, zakresy, długości), kwoty Decimal | Schematy Pydantic z ograniczeniami; parser JSON czyta liczby jako `Decimal` i odrzuca `NaN` / `Infinity`; IBAN z sumą kontrolną; linki tylko `http(s)` (`HttpUrl`, `javascript:` → 422) | `config/api.py:35`, `config/api.py:42`; `apps/accounts/schemas.py:43`; `apps/apartments/schemas.py:27`; `apps/maintenance/schemas.py:20`; test `apps/maintenance/tests/test_maintenance.py:58` | OK |
| V2 Logika | Limity nadużyć (linki logowania, zaproszenia, przekazania, test WhatsApp) | Link: 3 / e-mail i 10 / IP na 10 min; zaproszenie ponownie: 3 na okno; przekazanie: 3 / 10 min i 5 / dobę; usunięcie konta: limit linku; test WhatsApp: 3 / 10 min; „Sprawdź” Telegrama: 3 / 10 min (S20) | `apps/accounts/services.py:61`; `apps/apartments/services.py:378`, `:442`; `apps/accounts/deletion.py:64`; `apps/notifications/services.py:177`, `:252`; testy `apps/accounts/tests/test_magic_link.py:124`, `:137`, `apps/apartments/tests/test_tenancies.py:295`, `apps/apartments/tests/test_transfer.py:122`, `apps/notifications/tests/test_telegram.py` (`test_checking_a_waiting_code_is_rate_limited`) | Poprawione (S20); wyścig dwóch równoległych żądań: Akceptowane (S16); pierwsze zaproszenie bez limitu: Akceptowane (S13) |
| V3 Frontend | CSP z nonce, `frame-ancestors`, `nosniff`, `Referrer-Policy`, COOP, Permissions-Policy | `SECURE_CSP` z nonce, bez `unsafe-inline`; `frame-ancestors 'none'` i `X-Frame-Options: DENY`; `nosniff`, `Referrer-Policy: same-origin`, COOP `same-origin` (domyślne `SecurityMiddleware`); `Permissions-Policy` z własnego middleware; admin bez naruszeń CSP | `config/settings.py:52`, `:53`, `:123`, `:134`; `config/middleware.py:11`; testy `config/tests/test_headers.py:22`, `:42`, `e2e/test_csp.py:15` | Poprawione (B2, B11) |
| V3 Frontend | Ciasteczka `Secure`, `HttpOnly` (sesja), `SameSite` | Sesja: `HttpOnly` (domyślne), `Secure` poza `DEBUG`, `SameSite=Lax`; ciasteczko CSRF `Secure` (czyta je SPA, więc bez `HttpOnly` — wzorzec Django); `smoke_live` sprawdza `Secure` na serwerze | `config/settings.py:150`–`:154`; test `config/tests/test_smoke_live.py:98` | OK; prefiks `__Host-`: User (S17) |
| V3 Frontend | HSTS i przekierowanie na HTTPS | Z `.env` (`SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD`), domyślnie wyłączone do potwierdzenia, że proxy podaje `X-Forwarded-Proto`; `check --deploy` przypomina (`security.W004`, `W005`, `W008`, `W021`) | `config/settings.py:249`–`:253`; test `config/tests/test_checks.py` (`test_hsts_for_subdomains_and_preload_come_from_the_env`) | User (najpierw redirect, potem HSTS 31536000, na końcu subdomeny i preload) |
| V4 API | CSRF dla sesji, metody HTTP, `Content-Type`, błędy bez szczegółów wewnętrznych | `django_auth` sprawdza CSRF dla metod modyfikujących, endpointy publiczne wołają `require_csrf`; metody według dekoratorów Ninja, widoki stron `require_safe`; błędy `{code, detail}` bez tracebacku; dokumentacja API tylko z `DEBUG` | `config/api.py:49`, `:52`, `:70`–`:84`; `apps/accounts/services.py:41`; testy `apps/accounts/tests/test_magic_link.py:153`, `:175` | OK; `Content-Type` nie jest sprawdzany (parser czyta JSON zawsze): Akceptowane (S18) |
| V5 Pliki | Okładki: limit rozmiaru i wymiarów, weryfikacja typu, losowa nazwa, ponowny zapis bez EXIF | 5 MB; Pillow tylko JPEG / PNG / WebP (`formats=`), `draft()` dla JPEG, ostrzeżenie o bombie jako błąd, 40 Mpx, obrót z EXIF, dłuższy bok ≤ 2400 px, zapis od nowa bez EXIF, komentarza JPEG i profilu kolorów PNG, nazwa `uuid4`; żądanie ponad 6 MB = 413 przed odczytaniem treści (`RequestSizeMiddleware`), formularz sprawdza rozmiar przed wysłaniem; w panelu admina okładka tylko do odczytu | `apps/apartments/services.py:43`, `:88`, `:91`, `:95`, `:98`, `:106`, `:124`; testy `apps/apartments/tests/test_apartments.py:244`, `:271` | Poprawione (B4, S5, S6) |
| V5 Pliki | Pliki użytkowników nie są wykonywane, podawane z nagłówkami (`nosniff`, cache prywatny) | Tylko okładki w `MEDIA_ROOT`, poza katalogiem kodu; widok `media` z `Cache-Control: private` i `nosniff` (middleware) | `config/views.py:27`–`:34`; test `config/tests/test_serving.py:40` | OK |
| V6 Uwierzytelnianie | Magic Link: entropia, skrót w bazie, jednorazowy, TTL, limit, bez wyliczania kont | `secrets.token_urlsafe(32)`; w bazie SHA-256; zużycie warunkowym `UPDATE` (dwa równoległe żądania: wygrywa jedno); 15 min / 24 h; limit jak V2; `request-link/` zawsze 204 | `apps/accounts/services.py:106`, `:117`, `:142`–`:150`, `:168`, `:184` | OK; różnica czasu odpowiedzi przy wysyłce maila: Akceptowane (S8) |
| V6 Uwierzytelnianie | Brak logowania hasłem (także admin), odcięcie dostępu blokuje link | Konta bez haseł (pole hasła niesie tylko skrót sesji); `/admin/login/` → `/login`; odcięty bez innego dostępu dostaje 403 zamiast sesji | `apps/accounts/models.py:42`; `config/urls.py:12`; `apps/accounts/services.py:190`; testy `config/tests/test_headers.py:61`, `apps/apartments/tests/test_handover.py:35` | Poprawione (B5); bez MFA: Akceptowane (S11) |
| V7 Sesje | Wygasanie, wylogowanie, unieważnienie sesji przy odcięciu i usunięciu konta | Sesja 30 dni (specyfikacja); `logout/`; `end_sessions` (nowy skrót hasła) przy odcięciu i usunięciu konta; `clearsessions` w timerze | `config/settings.py:151`; `apps/accounts/api.py:74`; `apps/accounts/services.py:196`; `apps/apartments/services.py:415`; `apps/accounts/deletion.py:105`; `/deploy.sh:65`; test `apps/accounts/tests/test_magic_link.py:271` | OK; 30 dni bez odnowienia: Akceptowane (S12) |
| V8 Autoryzacja | Kontrola na obiekcie (członkostwo, rola), obcy obiekt = 404, testy IDOR | Każdy endpoint mieszkania przez `get_membership` / `require_owner`; listy przez `member_apartments`; lista zamian sprzątania filtrowana dostępem, a odcięcie anuluje oczekujące zamiany tej osoby w mieszkaniu (S10) | `apps/apartments/access.py:27`, `:43`, `:50`; `apps/cleaning/services.py:348`; `apps/apartments/services.py:410`; testy `apps/apartments/tests/test_apartments.py:73`, `apps/apartments/tests/test_rooms.py:148`, `apps/apartments/tests/test_tenancies.py:260`, `apps/utilities/tests/test_exclusions.py:63`, `apps/cleaning/tests/test_cleaning.py` (`test_a_cut_off_tenant_no_longer_sees_the_swaps_of_that_apartment`) | Poprawione (S10) |
| V8 Autoryzacja | Dane wrażliwe innych osób (czynsz, telefon) według roli i wyboru właściciela | `Apartment.residents_see` (NONE / SHARES / SHARES_AND_RENTS) w rozliczeniach, raporcie PDF i pulpicie; nazwisko i telefon widzi tylko właściciel i sama osoba | `apps/utilities/services/billing.py:182`; `apps/reports/services.py:124`; testy `apps/utilities/tests/test_visibility.py`, `apps/apartments/tests/test_tenancies.py:137` | OK; właściciel widzi dane istniejącego konta po wpisaniu e-maila: Akceptowane w trybie prywatnym (S1, Q); były lokator bez odcięcia widzi bieżące dane: Akceptowane (S9) |
| V9 Tokeny samodzielne | JWT itp. | Brak: sesja Django i nieprzezroczyste tokeny Magic Link | — | N/D |
| V11 Kryptografia | Losowość (`secrets`), szyfrowanie sekretów w bazie (Fernet), rotacja kluczy | `secrets` dla tokenów i kodu Telegrama (kod w bazie jako SHA-256); numer i klucz WhatsApp szyfrowane `MultiFernet` (pierwszy klucz szyfruje, wszystkie odszyfrowują); brak klucza na serwerze = E008 | `apps/core/crypto.py:27`; `apps/notifications/services.py:233`; `config/checks.py:94` | OK; brak komendy przeszyfrowania przy rotacji: Akceptowane (S14) |
| V12 Komunikacja | TLS na proxy, `X-Forwarded-Proto`, połączenia wychodzące po HTTPS (Telegram, CallMeBot, SMTP TLS) | HTTPS kończy się na proxy; `SECURE_PROXY_SSL_HEADER` tylko z `NUM_PROXIES` (E007 wymaga go na serwerze); stałe adresy `https://` Telegrama i CallMeBot; SMTP z TLS domyślnie; baza zdalna bez `sslmode=require` = W002 | `config/settings.py:170`, `:223`; `config/checks.py:83`, `:111`, `:126`; `apps/notifications/telegram.py:34`; `apps/notifications/whatsapp.py:16`; test `config/tests/test_checks.py:83` | Poprawione (S3, S4); `NUM_PROXIES` 1 czy 2 i zapora na port gunicorna: User (S2) |
| V13 Konfiguracja | `DEBUG` wyłączony, `check --deploy`, sekrety poza repo, skan sekretów | `check --deploy` przed migracją: E001–E009, W001–W002; `.env` w `.gitignore`; gitleaks w pre-commit i w `audit.sh` | `config/checks.py:23`; `/deploy.sh:55`; `/scripts/audit.sh:15`; `/.pre-commit-config.yaml:24` | Poprawione (B13); `pre-commit install` lokalnie: User |
| V13 Konfiguracja | Zależności przypięte z hashami, audyt podatności | Serwer instaluje lock z `--require-hashes`; `audit.sh`: pip-audit (lock), `pnpm audit --prod` (high+), bandit | `/deploy.sh:502`; `/scripts/audit.sh:10`–`:14`; `pyproject.toml:54` | OK; audyt przy deployu na pytanie: Akceptowane (S19) |
| V14 Dane | Minimalizacja, polityka prywatności, usunięcie / anonimizacja konta, kopie 30 dni | Polityka PL / EN (szkic z polami `[…]`); usunięcie konta zostawia imię z dopiskiem; kopie bazy ≤ 30 dni; prośby o link ≤ 30 min, tokeny dobę po wygaśnięciu lub użyciu (`prune_auth`) | `config/templates/public/privacy.pl.html:49`–`:54`; `apps/accounts/deletion.py:105`; `scripts/backup_db.sh:19`, `:39`; `apps/accounts/management/commands/prune_auth.py:23`; test `apps/accounts/tests/test_magic_link.py:293`, `config/tests/test_public.py:60` | Poprawione (S15); treść polityki: User (B14, Q) |
| V15 Architektura | Izolacja mieszkań, statyczna analiza (mypy, bandit), brak niebezpiecznych funkcji | Izolacja jak V8; mypy strict i bandit w bramce / audycie; grep `pickle\|yaml.load\|subprocess\|os.system` w `apps/`, `config/` = 0 trafień | `apps/apartments/access.py:27`; `pyproject.toml:54` | OK |
| V16 Logi i błędy | Logi bez tokenów i kluczy, błędy 500 w logu, alert o kopii | Zdarzenia `Security:` (limit z rodzajem akcji, zły token, odcięcie, przekazanie, usunięcie konta; e-mail tylko jako skrót); nieudany CSRF (z sesją i bez) loguje Django (`django.security.csrf`, poziom WARNING także bez `DEBUG`); testy, że token i klucze nie trafiają do logu; traceback 500 na stderr (journald); mail do superuserów, gdy kopia padnie | `apps/accounts/services.py:72`, `:182`; `apps/apartments/services.py:418`, `:536`; `apps/accounts/deletion.py:106`; `config/settings.py:181`, `:190`; testy `apps/accounts/tests/test_magic_link.py:72`, `:175`, `apps/notifications/tests/test_telegram.py:135`, `apps/notifications/tests/test_whatsapp.py:81` | Poprawione (S7); alertów o zdarzeniach `Security:` brak (tylko log): Akceptowane |

## OWASP Top 10 2025

| Kategoria | Co sprawdzone | Dowód | Status |
|---|---|---|---|
| A01 Broken Access Control | Członkostwo i rola na każdym endpoincie mieszkania, obcy obiekt = 404, odcięcie = 403 i koniec sesji; lista zamian filtrowana dostępem | `apps/apartments/access.py:27`; `apps/cleaning/services.py:348`; testy IDOR jak V8 | Poprawione (S10) |
| A02 Security Misconfiguration | `check --deploy` (E001–E009, W001–W002), CSP, Permissions-Policy, dokumentacja API tylko z `DEBUG`, admin bez logowania hasłem | `config/checks.py:23`; `config/settings.py:123`; `config/api.py:52`; `config/urls.py:12` | Poprawione (B2, B5, B11, S4); zapora i HSTS: User (S2) |
| A03 Software Supply Chain Failures | Lock z hashami, pip-audit, `pnpm audit`, `pnpm-lock.yaml`, gitleaks; skrypty frontendu z własnej domeny (bez CDN) | `/deploy.sh:502`; `/scripts/audit.sh:10`–`:15` | OK; audyt przy deployu na pytanie: Akceptowane (S19) |
| A04 Cryptographic Failures | Tokeny `secrets` + SHA-256, Fernet dla sekretów WhatsApp, TLS do bazy (W002), SMTP TLS, wychodzące HTTPS | `apps/accounts/services.py:106`; `apps/core/crypto.py:27`; `config/checks.py:111` | Poprawione (S4) |
| A05 Injection | ORM, autoescape, interpolacja Vue, escape w PDF, linki tylko `http(s)`, `Decimal` zamiast `float` | `apps/core/pdf.py:75`; `apps/maintenance/schemas.py:20`; `config/api.py:42` | OK |
| A06 Insecure Design | Tryb prywatny, limity, zgoda drugiej strony (zamiana, przekazanie), potwierdzenie usunięcia konta linkiem, oddzielne saldo mediów i zakupów | `apps/apartments/services.py:442`; `apps/accounts/deletion.py:64` | OK; S1, S13, S16: Akceptowane do czasu `ALLOW_PUBLIC_SIGNUP` |
| A07 Authentication Failures | Magic Link (jednorazowy, TTL, limit, bez wyliczania kont), brak haseł, odcięcie blokuje link | `apps/accounts/services.py:142`, `:168`, `:190` | OK; S8, S11, S12: Akceptowane |
| A08 Software or Data Integrity Failures | Deploy z lokalnego buildu i locka z hashami; brak deserializacji niezaufanych danych; publikacja rozliczeń i wpłaty w transakcjach | `/deploy.sh:502`; grep `pickle\|yaml.load` = 0 | OK |
| A09 Security Logging and Alerting Failures | Zdarzenia `Security:` w logu, bez sekretów; nieudany CSRF przez `django.security.csrf`; alert o kopii bazy | `apps/accounts/services.py:72`; `config/settings.py:181`, `:190` | Poprawione (S7); alertowanie zdarzeń: Akceptowane |
| A10 Mishandling of Exceptional Conditions | Jednolite błędy API; kolejka wysyłki zapisuje każdy wyjątek jako `error_<Typ>` i ponawia; błąd SMTP nie przerywa zapisu; limity czasu SMTP, Telegrama, bazy | `config/api.py:70`–`:84`; `apps/notifications/services.py:115`, `:370`; `apps/apartments/services.py:374`; `config/settings.py:172` | OK |

## Uwagi przeglądu (`flatflow-review`, zadanie 35)

| Nr | Uwaga | Decyzja |
|---|---|---|
| S1 | Właściciel zapraszający istniejące konto widzi jego imię, nazwisko i telefon | Akceptowane w trybie prywatnym (konta zakłada tylko właściciel; user 22.12.2026: według rekomendacji); do poprawy przed `ALLOW_PUBLIC_SIGNUP=True` |
| S2 | Port gunicorna jest otwarty z internetu z pominięciem proxy (fałszywe `X-Forwarded-For`) | User: zapora na adresy proxy (W18 Etapu 5) |
| S3 | Podpowiedź E007 nie mówi o dwóch proxy (Cloudflare + mikr.us) | Poprawione: `config/checks.py:89` |
| S4 | Zdalna baza z domyślnym `sslmode=prefer` może łączyć się bez TLS | Poprawione: W002 (`config/checks.py:111`), test `config/tests/test_checks.py:83` |
| S5 | Rozmiar okładki sprawdzany po odebraniu całego pliku | Poprawione 23.12.2026: `RequestSizeMiddleware` (`config/middleware.py`) odrzuca żądanie po `Content-Length`, zanim kontrola CSRF odczyta formularz; test `config/tests/test_request_size.py`. Wcześniej akceptowane, bo ruch ograniczało Cloudflare (100 MB), ale `mieszkownik.pl` wskazuje prosto na mikr.us, a plik na dysk mógł wysłać każdy, także bez konta |
| S6 | Pillow otwierał każdy format, JPEG dekodowany w pełnym rozmiarze | Poprawione: `formats=` i `draft()` (`apps/apartments/services.py:106`); komentarz JPEG (COM) też usuwany (review zadania 36) |
| S7 | Brak śladu zdarzeń bezpieczeństwa w logu | Poprawione: linie `Security:` (V16); nieudany CSRF na endpointach z sesją ginął (logger `django` tylko od ERROR) — teraz `django.security.csrf` od WARNING (review zadania 36) + test |
| S8 | Czas odpowiedzi `request-link/` zdradza, czy konto istnieje (wysyłka maila) | Akceptowane (W17 Etapu 5): limit 3 / e-mail i 10 / IP |
| S9 | Zarchiwizowany lokator bez odcięcia widzi bieżące dane mieszkania | Akceptowane (D19 Etapu 1; user 22.12.2026): właściciel usuwa osobę z mieszkania jedną akcją (koniec pobytu + odcięcie, H8 Etapu 10) |
| S10 | Lista zamian sprzątania pokazywała zamiany z mieszkania po odcięciu; oczekująca zamiana odciętej osoby mogła zostać przyjęta (review zadania 36) | Poprawione: `swaps_of` przez `member_apartments`, odcięcie anuluje oczekujące zamiany tej osoby w mieszkaniu (jak usunięcie konta) + test |
| S11 | Brak MFA dla staff | Akceptowane (user 22.12.2026: MFA niepotrzebne): jeden administrator, logowanie przez skrzynkę pocztową |
| S12 | Sesja 30 dni bez odnowienia | Akceptowane: wymaganie specyfikacji |
| S13 | Pierwsze zaproszenie (nowy pobyt) bez limitu | Akceptowane (user 22.12.2026: limitów nie ustawiać) |
| S14 | Brak komendy przeszyfrowania sekretów przy rotacji klucza | Akceptowane: `MultiFernet` odszyfrowuje starym kluczem, komenda gdy będzie potrzebna |
| S15 | Prośby o link i tokeny zostawały w bazie bez końca | Poprawione: `prune_auth` w timerze przypomnień + test |
| S16 | Dwa równoległe żądania mogą przekroczyć limit o jedno | Akceptowane: skutek najwyżej jeden mail więcej |
| S17 | Ciasteczka bez prefiksu `__Host-` (wspólna domena `mikrus.dev`) | Poprawione w Etapie 10 (H3): `__Host-sessionid` na HTTPS (`config/settings.py`, `session_cookie_name`, test w `config/tests/test_checks.py`); `csrftoken` bez prefiksu (czyta je SPA, Django sprawdza `Origin`) |
| S18 | API nie sprawdza nagłówka `Content-Type` | Akceptowane (informacyjne): CSRF i `SameSite` chronią przed wysłaniem formularza z innej strony |
| S19 | Pełny audyt zależności przy deployu jest opcjonalny | Akceptowane: `predeploy_check.sh` i data ostatniego audytu w raporcie deployu |
| S20 | „Sprawdź” Telegrama bez limitu (każde wywołanie czeka na Bot API) | Poprawione: 3 / 10 min (`apps/notifications/services.py:252`) + test |

## Demo (Etap 14, zadanie 71; 23.12.2026)

`ALLOW_DEMO=True` daje sesję każdemu z internetu, dlatego osobny przegląd. Domyślnie wyłączone.

| Ryzyko | Zabezpieczenie | Dowód | Status |
|---|---|---|---|
| Dostęp do prawdziwych mieszkań i do cudzej kopii (A01) | Gość jest zwykłym użytkownikiem bez pobytu poza swoją kopią: ta sama kontrola członkostwa, obce = 404 | `apps/demo/tests/test_demo.py` (izolacja dwóch kopii) | OK |
| Wyliczanie kont i danych: wpisany w demo adres prawdziwej osoby pokazałby jej nazwisko i telefon (S1) | Adres nie jest wyszukiwany ani zapisywany, osoba dostaje zmyślony w `@demo-copy.invalid` | `apps/apartments/services.py` (`_person`), `apps/accounts/services.py` (`give_account`); test: ślad po kopii = 0 | OK |
| Wysyłka spamu przez nasz serwer | `send_link` i kanały odmawiają (`refuse_demo`), poczta na `.invalid` nie wychodzi, przypomnienia pomijają kopie | testy blokad i przypomnień w `test_demo.py` | OK |
| Hosting cudzych plików | Wgrywanie zdjęcia zablokowane; reszta treści widoczna tylko w sesji gościa | `set_cover` + test | OK |
| Wejście z demo na prawdziwe konto i odwrotnie | Osoba demo nie dostaje linku, nie dołącza do mieszkań i nie przejmuje ich; zalogowany nie zakłada kopii (409) | `test_a_person_of_the_demo_joins_nothing_outside` | OK |
| CSRF, przejęcie sesji | `require_csrf` na `POST /api/auth/demo/`, nowy klucz sesji (`login`), koniec sesji razem z kopią | `apps/accounts/api.py` (`start_demo`) | OK |
| Zapełnienie bazy i obciążenie | 3 nowe kopie na 10 min i 5 naraz z sieci (IPv6 /64), 50 naraz na serwerze, 300 zmian i PDF w kopii, limity długości pól i list | `apps/demo/services.py`, `apps/accounts/auth.py`; test limitów; `apps/utilities/schemas.py` (`Components`) | Poprawione: licznik pomijał PDF jednego rachunku (`export-pdf/`); taryfa mogła mieć dowolnie wiele składników, a klon kopiował wszystkie (teraz do 30) |
| Limit na sieć da się ominąć fałszywym `X-Forwarded-For`, gdy port gunicorna jest otwarty (S2) | Skutek: ktoś zajmie wszystkie 50 kopii, demo odpowiada „spróbuj później”; prawdziwe konta działają | — | User: zapora i `NUM_PROXIES` z S2 przed włączeniem demo (zła wartość liczy adresy proxy zamiast gości) |
| Dane wpisane w demo | Kopia i sieć IP znikają po 24 h (timer co 15 min) lub od razu po „Zakończ demo”; w kopii zapasowej bazy do 30 dni | `prune_demo`; polityka prywatności, punkty 2 i 5 | OK |

## Skan dynamiczny (user)

Po deployu, z komputera z Dockerem (pasywny skan bazowy, bez ataków):

```bash
docker run --rm -t ghcr.io/zaproxy/zaproxy:stable zap-baseline.py -t https://mieszkownik.pl
```

Ostrzeżenia, których należy się spodziewać do czasu włączenia HSTS: brak
`Strict-Transport-Security`. Lighthouse (Chrome DevTools → Lighthouse) dla `/` i `/en/`: SEO,
dostępność i najlepsze praktyki.
