# Etap 9 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Strony publiczne | `config/public.py` (widoki `home`, `privacy`, `robots`, `sitemap`, `favicon`), szablony `config/templates/public/{base,home.pl,home.en,privacy.pl,privacy.en}.html`, wejście Vite `src/public.ts` (sam CSS: `styles/public.css` = tokeny + `@source` szablonów) | renderuje Django, bez JS aplikacji |
| Pliki statyczne | `frontend/public/` (Vite kopiuje do `dist/`, `collectstatic` → `/static/`): `favicon.svg`, `favicon.ico`, `apple-touch-icon.png`, `og-image.png`, `site.webmanifest`, `landing/*.webp` | ikony, obraz OG, zrzuty |
| Nagłówki | `django.middleware.csp.ContentSecurityPolicyMiddleware` + `SECURE_CSP` (Django 6.1), procesor kontekstu `csp`, `config/middleware.py` (`PermissionsPolicyMiddleware`) | CSP z nonce, Permissions-Policy |
| Okładki | `apartments/services.py` `set_cover` (Pillow: ponowny zapis) | bez EXIF, limit wymiarów |
| Admin | `config/urls.py`: `/admin/login/` → `/login` | konta bez haseł |
| Audyt | `docs/SECURITY_AUDIT.md`, `scripts/audit.sh` (gitleaks przez pre-commit) | ASVS 5.0 L2, Top 10 2025 |
| Retencja | komenda `prune_auth` (`apps/accounts/management/commands/`), w timerze przypomnień z `deploy.sh` | prośby o link i zużyte / wygasłe tokeny (B16) |
| Dane demo | komenda `seed_demo` (fikcyjne mieszkanie), test `backend/e2e/test_landing_shots.py` (marker `landing`) | zrzuty na stronę publiczną |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| B0 | Zakres z planu „Etapy 6–9” (strona publiczna, polityka RODO, SEO, CSP, audyt OWASP, materiały przygotowuje agent) | U |
| B1 | `/`: gość → strona publiczna PL, zalogowany → powłoka SPA (jak dziś). `/en/` → strona publiczna EN dla każdego (zalogowany widzi „Otwórz aplikację” zamiast „Zaloguj się”). `/prywatnosc`, `/en/privacy` → polityka. Trasy przed catch-all SPA; catch-all wyłącza też `/en/…`. Strony bez skryptów aplikacji, tylko CSS z wejścia Vite `src/public.ts`; `ensure_csrf_cookie` niepotrzebne (brak formularzy) | P |
| B2 | CSP (`SECURE_CSP`): `default-src 'self'`; `script-src 'self' nonce`; `style-src 'self' nonce` (Vue `:style` i Chart.js piszą przez CSSOM, co CSP przepuszcza); `img-src 'self' data:`; `font-src 'self'`; `connect-src 'self'`; `frame-ancestors 'none'`; `base-uri 'self'`; `form-action 'self'`; `object-src 'none'`. Z `DEBUG`: `http://localhost:40089` w `script-src` / `style-src`, `ws://localhost:40089` w `connect-src`, meta `csp-nonce` dla stylów HMR Vite. Nonce w tagach django-vite (`nonce=csp_nonce`). Admin Django sprawdzony w E2E (`e2e/test_csp.py`): bez naruszeń, więc bez `csp_override` | P |
| B3 | Bez własnych ostrzeżeń o HTTPS / HSTS: `check --deploy` Django już zgłasza `security.W008` (`SECURE_SSL_REDIRECT`) i `security.W004` (HSTS); README opisuje kolejność włączania (W8 Etapu 5). Dublowanie byłoby szumem. Numer `flatflow.W002` zajęła kontrola TLS do bazy (B15) | P |
| B4 | Okładka: Pillow otwiera plik tylko jako JPEG / PNG / WebP (`formats=`), ostrzeżenie o bombie dekompresyjnej jako błąd, więcej niż 40 Mpx (`COVER_MAX_PIXELS`; PNG i WebP od Etapu 14 12,5: E27) = 400 `image_dimensions`; JPEG dekodowany od razu w zmniejszonej skali (`draft`), `ImageOps.exif_transpose`, zmniejszenie do 2400 px dłuższego boku, zapis od nowa w tym samym formacie (JPEG / WebP jakość 85, PNG `optimize`) bez EXIF | P |
| B5 | `/admin/login/` przekierowuje na `/login` (konta nie mają haseł; staff loguje się Magic Linkiem i wraca do `/admin/`) | P |
| B6 | `robots.txt` (widok): `Disallow: /apartments`, `/api/`, `/admin/`, `/auth/`, `/notifications`; `/login` i `/signup` otwarte (linkuje je strona główna, a robot musi przeczytać ich `noindex`; review zadania 36); `Sitemap: <SITE_URL>/sitemap.xml`. `sitemap.xml` (widok, bez `django.contrib.sitemaps`): 4 strony publiczne z `xhtml:link hreflang` | P |
| B7 | Powłoka SPA: `<meta name="robots" content="noindex">` + nagłówek `X-Robots-Tag: noindex`; favicon z pliku zamiast data-URI; `apple-touch-icon`, `site.webmanifest`. `/favicon.ico` → 301 na `/static/favicon.ico` (przeglądarki i roboty pytają o korzeń) | P |
| B8 | Strony publiczne: `<title>`, `description`, OG (`og:title`, `og:description`, `og:image` 1200×630, `og:url`, `og:locale`), `twitter:card summary_large_image`, `canonical`, `hreflang` pl / en / x-default. Obrazy ikon i OG generuje `backend/scripts/brand_images.py` (Pillow + DejaVu, jak PDF), pliki w repo | P |
| B9 | Tytuł karty w aplikacji: `meta.title` tras (klucz i18n) + `router.afterEach` → `Widok · FlatFlow`; zmiana języka odświeża tytuł | P |
| B10 | `seed_demo`: mieszkanie „Słoneczna 12” z fikcyjnymi osobami (Anna — właścicielka, Bartek, Celina), mediami, dwoma opublikowanymi miesiącami, zakupami, grafikiem, serwisem; zrzuty pulpitu (desktop, telefon) przez `pytest -m landing e2e` do `frontend/public/landing/` (WebP). Nie w bramce, jak `screens` | P |
| B11 | `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()` na każdej odpowiedzi (mały middleware) | P |
| B12 | `docs/SECURITY_AUDIT.md`: tabele ASVS 5.0 L2 (rozdziały V1–V16; V10 OAuth i V17 WebRTC nie dotyczą) i OWASP Top 10 2025 (A01–A10); kolumny: wymaganie, stan, dowód `plik:linia`, status (OK / Poprawione / Akceptowane / Nie dotyczy / Do sprawdzenia przez usera). Listy z wiedzy, bez dostępu do sieci | Q (user weryfikuje aktualną wersję list) |
| B13 | `scripts/audit.sh`: gitleaks przez `pre-commit run gitleaks --all-files` (hook już w `.pre-commit-config.yaml`), czytelny komunikat, gdy `pre-commit` nie jest zainstalowany (krok pominięty, nie błąd) | P |
| B14 | Polityka prywatności: szkic z polami do uzupełnienia przez usera (administrator, adres, e-mail kontaktowy), data wersji; role: właściciel mieszkania decyduje o danych swoich mieszkańców, operator FlatFlow przetwarza je w jego imieniu, a o danych kont (logowanie, kanały) decyduje sam. Odbiorcy: mikr.us (serwer, baza), Cloudflare (proxy domeny), dostawca poczty, Telegram i CallMeBot tylko po włączeniu kanału. Przekazanie poza EOG (Cloudflare, Telegram, CallMeBot) do weryfikacji | Q (user + prawnik weryfikuje treść) |
| B15 | `check --deploy`: ostrzeżenie `flatflow.W002`, gdy PostgreSQL jest na innej maszynie, a `DATABASE_URL` nie ma `sslmode=require` / `verify-ca` / `verify-full` (domyślne `prefer` psycopg po cichu przyjmuje połączenie bez TLS). Ostrzeżenie, nie błąd: deploy idzie dalej, user dopisuje `?sslmode=require` | P |
| B16 | Retencja danych logowania (polityka, §5): komenda `prune_auth` w timerze przypomnień (co 15 min) usuwa prośby o link starsze niż okno limitu (10 min, więc najwyżej ~25 min) i tokeny dobę po wygaśnięciu albo użyciu | P |
| B17 | Zdarzenia bezpieczeństwa w logu (stderr → journald) z prefiksem `Security:`: przekroczony limit z rodzajem akcji (`link`, `telegram`, `transfer`; skrót klucza, nie adres), zły / użyty / wygasły token, token odciętego lub nieaktywnego konta, odcięcie i przywrócenie dostępu, przekazanie mieszkania, usunięcie konta. Nieudany CSRF (z sesją i bez) loguje sam Django: logger `django.security.csrf` od WARNING także bez `DEBUG` („Forbidden (CSRF …): <ścieżka>”). Bez alertów (jeden administrator) | P |
| B18 | „Sprawdź” Telegrama: ten sam licznik co linki logowania (`check_rate_limit("telegram:<id>", ip)`, 3 / 10 min), bo każde wywołanie czeka na Bot API; liczone tylko, gdy czeka ważny kod | P |

## Przegląd bezpieczeństwa (zadanie 35)

`flatflow-review` przejrzał kod według ASVS 5.0 L2 i Top 10 2025; uwagi S1–S20 z decyzjami są w
`docs/SECURITY_AUDIT.md` (tabela „Uwagi przeglądu”). Poprawione: S3 (podpowiedź E007 o dwóch
proxy), S4 (B15), S6 (`formats=`, `draft`), S7 (B17), S10 (lista zamian sprzątania przez
`member_apartments`: po odcięciu nie widać zamian z tego mieszkania), S15 (B16), S20 (B18); każda
z testem. Akceptowane z powodem: S5, S8, S9, S12, S14, S16, S18, S19; do decyzji usera (Q): S1
(właściciel widzi dane istniejącego konta przy zaproszeniu — przed publiczną rejestracją), S11
(MFA), S13 (limit pierwszego zaproszenia — przed publiczną rejestracją); na serwerze (User): S2
(zapora), S17 (`mikrus.dev` na Public Suffix List, prefiks `__Host-`).

## Review końcowe (zadanie 36)

`flatflow-review` (8/10) na zmianach Etapu 9. Potwierdzone i poprawione:

- `scripts/audit.sh`: polecenie pre-commit w zmiennej tekstowej rozpadało się na spacji w ścieżce
  repo (`FlatFlow — kopia`), więc krok gitleaks zawsze padał; teraz tablica bash. Sam hook
  (`pre-commit run gitleaks --all-files`) przechodzi.
- S10 dokończone: odcięcie dostępu anuluje oczekujące zamiany sprzątania tej osoby w mieszkaniu
  (jak usunięcie konta), więc druga strona nie przyjmie zamiany z kimś, kto nie widzi mieszkania.
- B17: nieudany CSRF na endpointach z sesją nie zostawiał śladu (logger `django` od ERROR):
  `django.security.csrf` od WARNING, własna linia w `require_csrf` usunięta (dublowała).
- B1: catch-all SPA nie wyłączał `/en…`: `/en` dostaje ukośnik, nieznana strona `/en/…` = 404.
- `smoke_live` sprawdza też stronę publiczną `/` (arkusz stylów z buildu).
- Linia `Security: rate limit` podaje rodzaj akcji (`link`, `telegram`, `transfer`).
- Okładka: usuwany też komentarz JPEG (COM), który Pillow kopiuje przy zapisie.
- B6: `/login` i `/signup` otwarte w `robots.txt` (robot musi zobaczyć ich `noindex`).
- Strona główna: `<source>` zrzutu telefonu z wymiarami (bez przesunięcia układu); linki
  językowe w stopce z `PAGES` zamiast wpisanych ścieżek.
- Polityka prywatności: IP i skrót zapisuje też link usunięcia konta, propozycja przekazania i
  „Sprawdź” Telegrama.
- `seed_demo`: ostatni rachunek jest po terminie w każdy dzień miesiąca (przed 10. miesiące kończą
  się o jeden wcześniej).
- Testy: odsyłki S10 / S20 zamiast B10 / B20; test limitu Telegrama sprawdza, że limit odpowiada
  przed wywołaniem Bot API, a sprawdzenie bez kodu się nie liczy.

Odrzucone: pusty moduł JS wejścia `src/public.ts` (0 B, cache na stałe; wejście jako sam plik CSS
wymagałoby sprawdzenia trybu dev z HMR; sprawdzone i zmienione 2026-12-22: `src/styles/public.css` jest
wejściem, bo w dev strona mrugała bez stylów), link „O FlatFlow” w `PublicCard` prowadzi zalogowanego do
aplikacji (to dla niego właściwe miejsce), wspólny licznik IP dla „Sprawdź” Telegrama i linków
logowania (recenzent: akceptowalne; jeden użytkownik zajmuje najwyżej 3 z 10 miejsc).

## Podsumowanie etapu

- Strony publiczne PL / EN i szkic polityki prywatności (Django, bez JS aplikacji), SEO
  techniczne (meta, OG, `canonical`, `hreflang`, robots, sitemap, ikony, obraz OG, tytuły kart),
  `seed_demo` i zrzuty pulpitu na stronę główną.
- CSP z nonce bez `unsafe-inline`, `Permissions-Policy`, `noindex` aplikacji, okładki rysowane od
  nowa, admin bez logowania hasłem, W002, `prune_auth`, linie `Security:`, gitleaks w audycie.
- `docs/SECURITY_AUDIT.md`: ASVS 5.0 L2 i Top 10 2025 z dowodami, uwagi S1–S20, polecenie ZAP.
- Bramka (PostgreSQL): ruff, format, mypy 0; pytest 257 passed; vitest 62; E2E 2
  (`test_december_2026`, `test_csp`); `scripts/predeploy_check.sh` OK.
- Do potwierdzenia: B1–B11, B13, B15–B18 (P); pytania: B12, B14, S1, S11, S13 (Q); na serwerze:
  S2, S17, HSTS.

## Treść strony publicznej (B1)

Szkic oceniony przez sub-agenta w roli właściciela produktu (zadanie 30): zatwierdzony po
poprawkach. Poprawione: czynsz nie jest „dzielony” (stawka pobytu, opcjonalnie), dni pobytu
**albo** wagi pokoi, kanały poza aplikacją tylko dla ważnych zdarzeń według ustawień, notka o
zaproszeniu przy wyłączonej rejestracji, przycisk „Otwórz aplikację”, „Jak to działa” zamiast
„Jak zacząć”, kolejka zakupów wyjaśniona (najniższa suma roku), serwis z przypomnieniem przed i
po terminie, zdanie o usunięciu konta, nazwy języków w stopce, twarde spacje po
jednoliterowych wyrazach, EN: kod QR dla polskich aplikacji banków, terminy jak w `en.json`. Bez
„za darmo”, cen i lokalizacji serwera (nieustalone). Tekst końcowy jest w szablonach
`config/templates/public/home.{pl,en}.html`.
