# Etap 9 — strona publiczna, polityka prywatności, SEO, bezpieczeństwo: wymagania

Źródło: rozmowa z userem (grudzień 2026, plan „Etapy 6–9”: „SEO rekomendacja”, „audyt OWASP
rekomendacja”, „polityka prywatności tak, RODO ważne”, materiały przygotowuje agent). Tryb pracy
jak w Etapach 6–8 (G0): bez pytań w trakcie, decyzje P w `design.md`, pytania Q na koniec całości.

## 1. Strona publiczna i polityka prywatności

- 1.1 Niezalogowany gość pod `/` widzi stronę o FlatFlow (PL), pod `/en/` po angielsku: co robi
  aplikacja, dla kogo, jak zacząć, przycisk logowania (rejestracja tylko przy
  `ALLOW_PUBLIC_SIGNUP`). Zalogowany pod `/` dostaje aplikację jak dziś.
- 1.2 Polityka prywatności (RODO) pod `/prywatnosc` i `/en/privacy`: administrator, zakres danych,
  cele i podstawy, odbiorcy (hosting, poczta, Telegram, CallMeBot), okresy przechowywania, prawa,
  usunięcie konta (anonimizacja), tylko niezbędne ciasteczka. Tekst oznaczony do weryfikacji przez
  usera (dane administratora, kontakt).
- 1.3 Link do polityki z logowania, rejestracji i stopki strony publicznej.
- 1.4 Strony publiczne działają bez JavaScriptu (renderuje je Django), w kolorach aplikacji.

## 2. SEO techniczne

- 2.1 Strony publiczne: tytuł i opis, Open Graph i Twitter (obraz 1200×630), `canonical`,
  `hreflang` PL / EN, poprawny `lang`.
- 2.2 `robots.txt` (bez stron aplikacji, API, admina, logowania) i `sitemap.xml` ze stronami
  publicznymi; adresy z `SITE_URL`.
- 2.3 Aplikacja (powłoka SPA) nie jest indeksowana (`noindex`: meta i nagłówek).
- 2.4 Favicon jako plik, ikona dla iOS, `site.webmanifest`; tytuł karty przeglądarki według
  widoku aplikacji.
- 2.5 Zrzuty aplikacji na stronie publicznej z fikcyjnych danych (nie z arkusza Na Krzywka).

## 3. Bezpieczeństwo

- 3.1 Content Security Policy z nonce na każdej stronie (aplikacja, strony publiczne, admin), bez
  `unsafe-inline` dla skryptów; Permissions-Policy; bez naruszeń CSP w przeglądarce (test E2E).
- 3.2 Okładka mieszkania zapisywana na nowo (bez metadanych EXIF, z poprawną orientacją, rozsądny
  rozmiar); obraz-bomba (dekompresja) odrzucony kodem błędu.
- 3.3 Panel admina bez logowania hasłem (konta nie mają haseł): wejście przez Magic Link.
- 3.4 Przegląd OWASP: lista kontrolna ASVS 5.0 poziom 2 i Top 10 2025 w `docs/SECURITY_AUDIT.md`
  (stan, dowód plik:linia, status), potwierdzone braki poprawione; skan sekretów w `audit.sh`;
  polecenie skanu ZAP dla usera.

## 4. Jakość

- 4.1 Testy backendu (strony publiczne, robots, sitemap, nagłówki, CSP i nonce, okładki), vitest,
  E2E bez naruszeń CSP.
- 4.2 Pełna bramka na PostgreSQL z E2E, `predeploy_check.sh`, review, podsumowanie całości z
  pytaniami Q i krokami dla usera.
