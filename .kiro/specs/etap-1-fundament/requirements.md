# Etap 1 — Fundament, Auth, i18n i Lokale: wymagania

Źródło: `docs/FlatFlow_Specyfikacja.md` §3 (role, Magic Link), §4.1 (modele rdzenia), §7 (endpointy
Auth i Lokale), §9 (Test 5), §10 (Etap 1 i jego DoD); `DEPLOYMENT_OUTLINE.md` §5 pkt 1 (pliki
fundamentu).

Definition of Done ze specyfikacji: tworzenie mieszkania i pokoi, zaproszenie lokatora Magic Linkiem,
podmiana lokatora, odcięcie dostępu (Test 5), testy uprawnień i rate limitingu w pytest.

## R1. Fundament projektu

- R1.1 Monorepo `backend/` (Django 6.1 + Django Ninja, Pydantic v2, OpenAPI 3; spec: Django 5.x,
  zmiana uzgodniona — D1) i `frontend/` (pusty do Etapu 4).
- R1.2 Konfiguracja z `backend/.env` przez django-environ; sekrety tylko w `.env` (poza gitem).
- R1.3 PostgreSQL przez `DATABASE_URL`; `docker-compose.yml` z PostgreSQL 16 dla dev.
- R1.4 Jakość: ruff (lint + format), mypy strict, pytest + pytest-django; `pyproject.toml`;
  `requirements.txt` / `-prod` / `-dev` / `-lock` (hashe).
- R1.5 Testy nie zależą od lokalnego `.env` (poza połączeniem z bazą); test pilnuje, że każdy klucz
  env z settings ma wartość w profilu testowym.
- R1.6 Lokalny serwer dev na porcie 40088.

Akceptacja: bramka (ruff, format, mypy, pytest) zielona; `manage.py check` bez błędów.

## R2. Konta i Magic Link (§3, §4.1 `User`, `MagicLoginToken`)

- R2.1 `User` bez hasła: `email` (unique), `display_name`, `preferred_language` (`pl`/`en`,
  domyślnie `pl`), `is_active`, `created_at`.
- R2.2 `POST /api/auth/request-link/` wysyła jednorazowy link logowania (TTL 15 min) w języku
  użytkownika; w bazie tylko SHA-256 tokenu; z `DEBUG=True` link w konsoli.
- R2.3 Rate limiting `request-link`: max 3 żądania / 10 min na e-mail i 10 / 10 min na IP → 429.
- R2.4 Odpowiedź `request-link` nie zdradza, czy konto istnieje.
- R2.5 `POST /api/auth/verify-token/` unieważnia token (jednorazowy) i otwiera sesję cookie
  (HttpOnly, Secure, SameSite=Lax, 30 dni) z CSRF.
- R2.6 `ALLOW_PUBLIC_SIGNUP=False` (domyślnie) blokuje `POST /api/auth/signup/`; `True` pozwala
  założyć konto właściciela bez zmian w kodzie. Konta lokatorów powstają przez zaproszenie.
- R2.7 `GET/PATCH /api/auth/me/` (profil, zmiana `preferred_language`, lista mieszkań),
  `POST /api/auth/logout/`.

Akceptacja: testy pytest dla linku, jednorazowości, wygaśnięcia, rate limitu, CSRF, signup on/off.

## R3. Mieszkania i pokoje (§4.1 `Apartment`, `Room`; §7 Lokale)

- R3.1 CRUD `/api/apartments/` (Owner): nazwa, adres, `billing_day` (2), `default_payment_due_days`
  (7), `rent_proration_mode`, waluta PLN, `theme_preset` (3 motywy), IBAN, odbiorca, BLIK, szablon
  tytułu przelewu.
- R3.2 `/api/apartments/{id}/cover/`: własne zdjęcie okładkowe (upload / usunięcie).
- R3.3 CRUD `/api/apartments/{id}/rooms/` (Owner): nazwa, `area_m2`, `cost_weight` (ręczna albo
  automatyczna z metrażu), `base_rent_monthly`, kolejność, aktywność; walidacja sumy wag.
- R3.4 Participant: podgląd mieszkania (w tym danych do przelewu/BLIK) i własnego pokoju.

## R4. Pobyty, rotacja i odcięcie dostępu (§1, §3, §4.1 `Tenancy`; §7)

- R4.1 CRUD `/api/apartments/{id}/tenancies/` (Owner): pobyt w pokoju z indywidualnym
  `monthly_rent` (domyślnie z `Room.base_rent_monthly`), rola `OWNER_RESIDENT` / `TENANT`, status
  `ACTIVE` / `SCHEDULED` / `ARCHIVED`.
- R4.2 Lokatorów się nie usuwa: koniec pobytu = `end_date` + `ARCHIVED`.
- R4.3 `/invite/`: zaproszenie e-mailem (token TTL 24 h) w języku lokatora.
- R4.4 `/replace/`: podmiana lokatora (archiwizacja + nowy pobyt w tym samym pokoju).
- R4.5 `/revoke-access/`: `access_revoked=True` na zarchiwizowanym pobycie → 403 do mieszkania;
  gdy użytkownik nie ma innego aktywnego mieszkania — blokada Magic Linka i unieważnienie sesji.
- R4.6 Participant widzi aktywnych współlokatorów.

Akceptacja: Test 5 — archiwizacja 30.09, nowy lokator od 01.10; po `access_revoked=True` były
lokator dostaje 403 i nie może wygenerować Magic Linka.

## R5. Wykluczenia mediów (§4.1 `TenancyUtilityExclusion`, §7)

- R5.1 CRUD `/api/tenancies/{id}/exclusions/` (Owner): wykluczenie pobytu z medium od daty (do
  daty), z powodem.
- R5.2 Participant widzi swoje wykluczenia.
- R5.3 Wymaga modelu `UtilityService` (§4.2) — w Etapie 1 sam model; jego API i kalkulator w Etapie 2.

## R6. Izolacja i uprawnienia (§3, `claude.md` zasada 3)

- R6.1 Każdy endpoint weryfikuje członkostwo w mieszkaniu i rolę; brak IDOR.
- R6.2 Testy uprawnień: Owner, Participant, obcy użytkownik, niezalogowany.

## R7. Dwujęzyczność

- R7.1 Maile (link logowania, zaproszenie) w `preferred_language` odbiorcy (PL/EN).
- R7.2 Błędy API ze stabilnym `code` do tłumaczenia po stronie frontendu.
