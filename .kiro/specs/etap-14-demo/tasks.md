# Etap 14 — zadania

- [x] 68. `apps/demo`: model, trzy mieszkania PL / EN wspólne z `seed_dev`, start, limity, usuwanie
- [x] 69. Blokady: e-maile, zaproszenia, kanały, zdjęcia, przekazanie, statystyki; testy HTTP
- [x] 70. Frontend: `/demo`, pasek, logowanie, ustawienia; strona główna i polityka PL / EN
- [x] 71. `/owasp-security`, pełna bramka, E2E, widoki w obu motywach (1440 px, 390 px), `/review-ff`
- [ ] 72. [user] zapora na port gunicorna (S2 w `docs/SECURITY_AUDIT.md`), `ALLOW_DEMO=True` w `.env`, `.env.example` od nowa, deploy z migracjami; po deployu zmierzyć czas „Rozpocznij demo” (ok. 1800 zapytań do zdalnej bazy)
- [x] 73. Po etapie: równe logo (dwa domki na siatce 40×32, `scripts/brand_images.py`) z ikoną karty na każdej stronie, nowe kosze (`TileArt`, `WasteName`), kontakt: `CONTACT_EMAIL`, sekcja i stopka stron publicznych, formularz `POST /api/contact/` w menu i w „Moje konto”; tam też rola w każdym mieszkaniu (`RolesPanel`); szkic wiadomości zostaje w karcie przeglądarki; historia zmian (`AuditPanel`): wpis w jednej linii
- [x] 74. SEO po Etapach 13–14 (podstawy: Etap 9): JSON-LD `WebSite` i `WebApplication` (bez FAQ: Google wycofał te wyniki w maju 2026; bez ocen, bo ich nie ma), `GOOGLE_SITE_VERIFICATION`, tytuły i opisy pod wyszukiwane frazy (limit 60 / 160 znaków w teście), `og-image-en.jpg`, nowe zrzuty pulpitu
- [ ] 75. [user] po deployu: Google Search Console (README, krok 8)
- [x] 76. Domena `mieszkownik.pl` (też `www`) i `kontakt@mieszkownik.pl` w dokumentacji, szablonie `.env` i testach; logo Mieszko (`scripts/brand_images.py`, `BrandMark.vue`, `public/base.html`, ikony, obrazy podglądu), Mieszko w demo i na zrzutach strony głównej
- [x] 78. HSTS dla subdomen i preload z `.env` (dotąd klucze były pomijane), `/review-ff` zadań 74–76 (8/10, bez blokerów): nowa wersja ikon (`?v=6`), `NUM_PROXIES=1` przy zmianie domeny
- [x] 79. `/owasp-security` i atak na wgrywanie zdjęcia oraz na wszystkie operacje API (cudze identyfikatory, cztery role; bez przecieków): limit wielkości żądania (S5), zdjęcie PNG bez profilu kolorów
- [x] 80. Publiczna rejestracja (E11–E13): zaproszenie łączy konto z mieszkaniem dopiero po przyjęciu (`apps/accounts/joining.py`, migracja `accounts/0010`), limit zaproszeń, niepotwierdzone konta, przekazanie bez zdradzania kont
- [x] 81. Były lokator przy publicznej rejestracji (E14), konta bez logowania 6 miesięcy (E13), uzupełniona polityka prywatności PL / EN i zdanie o zgodzie w panelu kanałów (E15); górny pasek stron publicznych mieści się od 320 px; `/review-ff`: E16, E17, w `deploy.sh` czyszczenie przed przypomnieniami
- [x] 82. [user] limit logów na serwerze (README, krok 1; user ustawił 23.12.2026)
- [x] 83. Wnioski z nagrania o ataku agenta AI (E18–E21): strażnik logów i raport dzienny, ogólny limit rejestracji, 404 dla ukrytych ścieżek, README „Gdy ktoś atakuje”
- [ ] 84. [user] po deployu: próba raportu (README, krok 6), kopia bazy poza serwerem (krok 5), weryfikacja dwuetapowa na poczcie, w OVH, mikr.us i GitHubie
- [ ] 85. [user] decyzja: tunel Cloudflare z WAF albo zapora na port 20264
- [ ] 77. [user] przełączenie domeny (Etap 13, „Zmiana domeny”)
