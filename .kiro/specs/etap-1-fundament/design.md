# Etap 1 — projekt i decyzje

## Aplikacje i modele

| App (`backend/apps/`) | Modele | Uwagi |
|---|---|---|
| `core` | — | `errors.py` (`ApiError`), `allocation.py` (Largest Remainder), `schemas.py` (typy Decimal) |
| `accounts` | `User`, `MagicLoginToken`, `LinkRequest` | `AUTH_USER_MODEL = "accounts.User"` |
| `apartments` | `Apartment`, `Room`, `Tenancy` | `access.py`: `get_membership`, `require_owner`, `is_locked_out` |
| `utilities` | `UtilityService`, `TenancyUtilityExclusion` | reszta modeli mediów w Etapie 2 |

Pola i precyzje jak w specyfikacji §4.1 / §4.2 (`UtilityService`). Dodatki spoza tabel
specyfikacji: `created_at` na `MagicLoginToken` i `Tenancy`, `User.is_staff` / `is_superuser`
(Django admin), model `LinkRequest` (D5).

## Endpointy (`/api/`)

| Metoda i ścieżka | Kto | Uwagi |
|---|---|---|
| `GET config/` | publiczny | `app_name`, `allow_public_signup`, `languages`; ustawia ciasteczko CSRF |
| `POST auth/request-link/` | publiczny + CSRF | 204 zawsze (D8), 429 po limicie |
| `POST auth/verify-token/` | publiczny + CSRF | 200 + profil; 400 `invalid_token`, 403 `access_revoked` |
| `POST auth/signup/` | publiczny + CSRF | 403 `signup_disabled` przy `ALLOW_PUBLIC_SIGNUP=False`; 204 |
| `GET / PATCH auth/me/`, `POST auth/logout/` | zalogowany | profil + lista mieszkań (`is_owner`) |
| `GET / POST apartments/` | zalogowany | lista: własne + pobyty z dostępem; tworzenie (D12) |
| `GET / PATCH / DELETE apartments/{id}/` | członek / Owner / Owner | DELETE tylko bez pobytów (409) |
| `POST / DELETE apartments/{id}/cover/` | Owner | multipart `file` (D25) |
| `GET / POST apartments/{id}/rooms/`, `PATCH / DELETE .../rooms/{rid}/` | członek (GET) / Owner | D18, D19 |
| `GET / POST apartments/{id}/tenancies/`, `PATCH .../{tid}/` | członek (GET) / Owner | brak DELETE (D17) |
| `POST .../tenancies/{tid}/archive/`, `replace/`, `invite/`, `revoke-access/` | Owner | D10, D32 |
| `GET / POST tenancies/{tid}/exclusions/`, `PATCH / DELETE .../exclusions/{eid}/` | Owner (+ GET właściciel pobytu) | D20 |

Błędy: `{"code": "...", "detail": "..."}` dla błędów z API (Ninja i własnych; 405, nieznane ścieżki
spoza routerów i 500 to odpowiedzi Django). Kody: `bad_request` (400, np. JSON nie do odczytania),
`not_authenticated` (401), `forbidden` (403),
`csrf_failed` (403), `not_found` (404), `validation_error` (422, `detail` = lista błędów pydantic),
`rate_limited` (429), `invalid_token`, `access_revoked`, `signup_disabled`, `owner_required`,
`apartment_creation_not_allowed`, `invalid_dates`, `room_inactive`,
`user_already_resident`, `room_in_use`, `area_required`,
`room_weights_exceed_one`, `apartment_has_tenancies`, `tenancy_archived`, `tenancy_not_archived`,
`owner_tenancy`, `invalid_image`, `image_too_large`, `opt_out_not_allowed`, `exclusion_overlap`.

## Decyzje i założenia

Status: **U** = uzgodnione z userem, **P** = do potwierdzenia (przyjęte przez agenta, łatwe do zmiany
przed Etapem 2), **Q** = pytanie otwarte.

| # | Decyzja | Status |
|---|---|---|
| D1 | Python 3.15 + Django 6.1 (spec: „Django 5.x”; decyzja usera 2026-12-19: zostajemy przy 3.15, podbijamy Django i Ninja). Django 6.1.4 i Ninja 1.8.0 deklarują Pythona 3.15; Ninja 1.8.0 jest najnowsza. 6.1 nie jest LTS: `bash scripts/setup_dev.sh --update` przejdzie w ramach `~=6.1` na 6.2 LTS, gdy wyjdzie | U |
| D2 | Lokalnie brak PostgreSQL i Dockera. `DATABASE_URL` obsługuje natywny PG (jak Imponderium) i `docker-compose.yml` (PG 16, spec). Do czasu PG dev działa na SQLite (`init_dev_env.py`), testy na SQLite to podgląd; etap zamyka przebieg na PG. `setup_dev.sh` wymaga PG (psql) | Q |
| D3 | Profil testowy w `config/test_profile.py` zamiast `backend/.env.pytest` z DEPLOYMENT_OUTLINE: reguła usera blokuje agentowi pliki `.env.*`. Pod pytest (i w bramce dla mypy: `FLATFLOW_TEST_PROFILE=1`) profil nadpisuje wszystkie klucze poza `DATABASE_URL`, `CONN_MAX_AGE`, `DB_STATEMENT_TIMEOUT_MS` | P |
| D4 | Szablon `backend/.env.example` (i `backend/.env`) generuje `backend/scripts/init_dev_env.py` z jednego `TEMPLATE` z opisem każdego klucza (ASCII; test pilnuje, że ma dokładnie klucze z `settings.py`). Agent nie może pisać plików `.env*` (reguła usera), więc oba pliki tworzy user poleceniem. Szablony `.env.{test,prod}.example` z DEPLOYMENT_OUTLINE — w Etapie 5 | P |
| D5 | Rate limit w tabeli `LinkRequest` (SHA-256 e-maila, IP, czas), nie w cache: działa przy wielu workerach gunicorna bez Redisa. Limity 3 / e-mail i 10 / IP na 10 min (spec: „np.”) jako stałe w settings. `signup` liczy się do tego samego limitu. Zaakceptowane: przy równoległej serii żądań limit może przepuścić o kilka więcej (liczenie bez blokady) | P |
| D6 | IP klienta: `NUM_PROXIES` ostatnich wpisów `X-Forwarded-For` (domyślnie 0 → `REMOTE_ADDR`) | P |
| D7 | Token: `secrets.token_urlsafe(32)`, w bazie SHA-256 hex; link `{SITE_URL}/auth/magic?token=...`; jednorazowość przez warunkowy `UPDATE ... WHERE used_at IS NULL` | P |
| D8 | `request-link` zawsze 204 (nieznany e-mail, konto zablokowane, wysłany link): brak enumeracji kont w treści odpowiedzi. Zaakceptowane do Etapu 5: znane konto odpowiada wolniej (synchroniczny SMTP), więc enumeracja po czasie odpowiedzi jest możliwa | P |
| D9 | Unieważnienie sesji przez zmianę hasha sesji użytkownika (`set_unusable_password()`), mechanizm Django znany ze zmiany hasła — działa dla wszystkich sesji bez przeszukiwania tabeli | P |
| D10 | `access_revoked` tylko na pobycie `ARCHIVED`, przełącznik (wartość `false` przywraca). 403 `access_revoked`, gdy wszystkie pobyty użytkownika w mieszkaniu są odcięte. Użytkownik „zablokowany” = ma odcięty pobyt i żadnego innego dostępu (własne mieszkanie albo nieodcięty pobyt): brak linku, `verify-token` → 403, sesje kończą się (kolejne żądania → 401). Przy publicznej rejestracji konto zostaje otwarte (E14 Etapu 14) | P |
| D11 | Zarchiwizowany, nieodcięty lokator zachowuje podgląd mieszkania (historia, wpłaty) | P |
| D12 | Tworzenie mieszkań: przy `ALLOW_PUBLIC_SIGNUP=False` tylko `is_staff` (pierwszy właściciel z `createsuperuser`, potwierdzone 2026-12-19) i użytkownicy, którzy już są Ownerem; zaproszony lokator nie może (403 `apartment_creation_not_allowed`). Przy `True` każdy zalogowany. Owner przy dodawaniu pobytu dla istniejącego konta widzi jego prawdziwe `display_name` — akceptowalne, bo Ownerzy są zaufani w trybie prywatnym; do przemyślenia przed publiczną rejestracją | U |
| D13 | Pierwszy właściciel: `manage.py createsuperuser --noinput` (`DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_DISPLAY_NAME`), potem Magic Link. Django admin działa po zalogowaniu linkiem (`is_staff`) | U |
| D14 | Rola pobytu wynika z osoby: właściciel mieszkania → `OWNER_RESIDENT`, inni → `TENANT` (nie jest polem wejściowym) | P |
| D15 | W pokoju może mieszkać naraz kilka osób (para; decyzja usera 2026-12-19), bez limitu. Osoba ma w mieszkaniu naraz jeden pobyt (409 `user_already_resident`); przeprowadzka do innego pokoju = nowy pobyt od następnego dnia. Etap 2, `BY_ROOM_WEIGHT`: user akceptuje oba warianty (2026-12-19), przyjmuję (a) — pokój płaci swoją wagę raz, osoby w nim dzielą ją równo; przy `EQUAL` i `PER_PERSON` każda osoba liczy się osobno | U |
| D16 | `status` zapisany; `ARCHIVED` jest wiążący, `ACTIVE` / `SCHEDULED` API wylicza z `start_date` względem dzisiaj. Niezarchiwizowany pobyt z minionym `end_date` nadal pokazuje `ACTIVE`: kalkulator Etapu 2 liczy z dat, nie ze statusu | P |
| D17 | Pobytów nie usuwa się (brak DELETE, spec; Django admin zostaje furtką na pomyłki). Mieszkanie: DELETE tylko bez pobytów (409). Pokój: DELETE tylko nieużywany (409), poza tym `is_active=False` — ale nie pokój z bieżącym lub przyszłym pobytem (409 `room_in_use`), żeby zajęty pokój nie wypadł z wag | P |
| D18 | Wagi: suma ręcznych wag aktywnych pokoi ≤ 1,0000 (400); < 1 dozwolone w trakcie konfiguracji. Etap 2 (decyzja usera 2026-12-19): publikacja okresu rozliczeniowego jest blokowana, gdy suma wag aktywnych pokoi ≠ 1,0000. Pokoje z `auto_weight_from_area` dzielą 1 − Σ wag ręcznych proporcjonalnie do metrażu (Largest Remainder co 0,0001). Zmiany wag i pobytów jednego mieszkania serializuje blokada wiersza `Apartment` (`select_for_update`) | U |
| D19 | Participant: pełny podgląd mieszkania (z danymi do przelewu); pokoje — tylko własne; pobyty — mieszkający widzi własne + aktywnych współlokatorów (już mieszkających) bez e-maila, czynszu i `access_revoked` (pola `null`); były lokator (bez bieżącego pobytu) tylko własną historię | P |
| D20 | Wykluczenie tylko dla medium z `allow_opt_out=True` z tego samego mieszkania; zakresy dat jednego medium w pobycie nie mogą się nakładać; widzi je Owner i właściciel pobytu | P |
| D21 | Liczby z JSON-a parsowane jako `Decimal` (`json.loads(parse_float=Decimal)` w parserze Ninja; `NaN` / `Infinity` → 400 `bad_request`): żaden float nie wchodzi do API. Decimal wychodzi jako string. Largest Remainder liczy na `fractions.Fraction`, więc równe reszty naprawdę remisują (wygrywa wcześniejsza pozycja) | P |
| D22 | Format błędów `{"code", "detail"}` dla wszystkich błędów API (także 400/401/404/422 z Ninja) | P |
| D23 | Maile jako szablony Django `apps/accounts/templates/accounts/email/<nazwa>.<pl\|en>.txt` (1. linia = temat), bez gettext (`compilemessages` wymaga GNU gettext). Konfiguracja w formacie `MAILERS` z Django 6.1 (ustawienia `EMAIL_*` są tam przestarzałe); klucze w `.env` zostają `EMAIL_*`. `DEBUG=True` → konsolowy backend maili, a link dodatkowo jawnym tekstem w logu `apps` (w mailu jest quoted-printable, token nie nadaje się do skopiowania); inaczej SMTP | P |
| D24 | `/api/docs` i `/api/openapi.json` tylko z `DEBUG`; sposób generowania typów TS ustalimy w Etapie 4 | P |
| D25 | Okładka: JPEG/PNG/WebP do 5 MB, weryfikacja Pillow (`forms.ImageField`), zapis `covers/<uuid>.<ext>`. W dev serwowane z `MEDIA_URL`; na produkcji (WhiteNoise nie serwuje mediów) — Etap 5. URL nieodgadywalny, ale bez kontroli dostępu. Limit 5 MB sprawdzany po odebraniu pliku: twardy limit rozmiaru żądania ustawia proxy w Etapie 5 | P |
| D26 | `docker-compose.yml`: `postgres:16`, port tylko na `127.0.0.1`, hasło wymagane ze zmiennej `FLATFLOW_DB_PASSWORD`. Niezweryfikowany (brak Dockera) | P |
| D27 | Waluta stała PLN (nie ma jej w danych wejściowych) | P |
| D28 | E-mail normalizowany do małych liter | P |
| D29 | IBAN: walidacja mod-97, 26 cyfr bez prefiksu → `PL...`. BLIK: 9–15 cyfr, opcjonalny `+` | P |
| D30 | `me` bez licznika nieprzeczytanych powiadomień do Etapu 3 (brak modelu `Notification`) | P |
| D31 | `signup` dla istniejącego e-maila wysyła zwykły link logowania (brak enumeracji) | P |
| D32 | Zaproszenie wysyłane przy tworzeniu pobytu (`send_invite`, domyślnie tak), nie dla właściciela; `invite/` wysyła ponownie, max 3 zaproszenia na osobę w 10 min (429); pobyt `ARCHIVED` → 409. Błąd SMTP przy zaproszeniu do nowego pobytu jest logowany, pobyt zostaje (201), Owner ponawia `invite/` | P |
| D33 | `PATCH` zapisuje tylko przesłane pola (`save(update_fields=...)`): zapis profilu nie nadpisze hasha sesji zmienionego w międzyczasie przez odcięcie dostępu | P |

### Review 2026-12-19 (`flatflow-review`, 8/10)

Poprawione: remisy w Largest Remainder (D21), tworzenie mieszkań przez zaproszonych lokatorów i
brak limitu zaproszeń (D12, D32), `save()` całego obiektu w PATCH (D33), `NaN` w JSON-ie i kod
`bad_request` (D21, D22), blokada mieszkania przy wagach i pobytach (D18), dezaktywacja zajętego
pokoju (D17), widok byłego lokatora (D19), błąd SMTP po zapisie pobytu (D32), różne `detail` 404
(wyrocznia istnienia ID), e-mail z admina bez normalizacji, brakujące testy (CSRF wszystkich
publicznych POST, IDOR obiektów podrzędnych z innego mieszkania).
Zaakceptowane i opisane: enumeracja po czasie odpowiedzi (D8), wyścig limitu (D5), limit rozmiaru
uploadu przez proxy (D25), `ACTIVE` po minionym `end_date` (D16), admin może usunąć pobyt (D17).
Odłożone: przy `ALLOW_PUBLIC_SIGNUP=True` konto powstaje przed potwierdzeniem e-maila (cudzy adres
z wybraną nazwą) — rozwiązane w Etapie 14 (zadanie 80).

## Przepływy

**Logowanie:** `GET /api/config/` (ciasteczko CSRF) → `POST request-link {email}` (nagłówek
`X-CSRFToken`) → mail z linkiem → SPA `/auth/magic?token=...` → `POST verify-token {token}` → sesja.

**Podmiana (Test 5):** `POST tenancies/{kamil}/replace/ {end_date: 2026-09-30, email, display_name,
start_date: 2026-10-01}` → Kamil `ARCHIVED`, nowy pobyt Przemka w tym samym pokoju, zaproszenie →
po rozliczeniu `POST tenancies/{kamil}/revoke-access/ {revoked: true}`.

## Załącznik A: `backend/.env` (dev) — generuje `backend/scripts/init_dev_env.py`, uruchamia user

Agent nie może zapisać `.env` (reguła usera, D4), więc szablon jest w skrypcie: losowy `SECRET_KEY`
(nie jest wypisywany), `DEBUG=True`, wszystkie klucze z `settings.py`, `DATABASE_URL` domyślnie SQLite
w `backend/db.sqlite3` (D2) albo z `--database-url`. Istniejącego pliku nie nadpisuje. Sprawdzony
2026-12-19 na kopii poza repo: migrate, `createsuperuser`, `/api/docs`, request-link → link w konsoli
→ verify-token, `/admin/`, mieszkanie, pokój, pobyt z zaproszeniem.

Rola bazy (PostgreSQL, raz, jako superuser): `CREATE ROLE flatflow LOGIN CREATEDB PASSWORD '...';`
— `CREATEDB` jest potrzebne pytestowi (baza `test_flatflow`) i `setup_dev.sh`.
