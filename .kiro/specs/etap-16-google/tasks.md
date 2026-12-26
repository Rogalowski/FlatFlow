# Etap 16 — zadania

- [x] 95. Backend: `apps/accounts/google.py`, trzy endpointy, ustawienia, `ConfigOut.google_login`, E010
- [x] 96. Testy backendu: przebieg, odmowy (state, nonce, aud, iss, exp, adres), konto zablokowane, rejestracja
- [x] 97. Frontend: `GoogleButton`, `GoogleView`, tokeny koloru, teksty PL i EN, typy API, testy
- [x] 98. Test E2E: logowanie i nowe konto z podstawionym Google
- [x] 99. Dokumentacja: prywatność, strona główna, README, SECURITY_AUDIT, steering, CLAUDE.md
- [x] 100. `/owasp-security`, bramki, zrzuty 1440 i 390 px w obu motywach, `/review-ff`
- [x] 103. Turnstile przy rejestracji (G10–G12): `apps/accounts/turnstile.py`, `TurnstileCheck.vue`, CSP, E011,
  smoke test, `watch_log`, polityka prywatności, README; `deploy.sh --restart` (W23 w `etap-5-deploy`)
- [x] 105. Przegląd bezpieczeństwa logowania przez Google (`/owasp-security`, `sharp-edges`): wspólny warunek
  `may_log_in`, testy osoby bez konta i zmiany sesji
- [x] 106. Umami (G13): `lib/visits.ts`, `src/public.ts`, CSP, polityka prywatności, README krok 12
- [x] 107. Przekierowanie z `www` (G14): `WithoutWwwMiddleware`
- [x] 108. Zakaz pentestów i testów obciążeniowych na Mikrusie: `CLAUDE.md`, `.kiro/steering/mikrus.md`, plik dla
  agentów AI (G15), próba limitu i skan ZAP przestawione na lokalną kopię
- [x] 109. Poprawki z użycia: `PhoneInput` (`+48` od razu, błąd przy polu), stopka na środku, kursor na liście mediów;
  sprzątanie: „Duplikuj z poprzedniego” i odhaczanie w kalendarzu (H12, H13 w `etap-10`)
- [x] 110. Kod z maila przy zmianie konta, odbiorcy i BLIK-a (G16–G18): `apps/apartments/payments.py`,
  `MailCodeDialog.vue`, `CodeInput.vue`, `PAYEE_CHANGED`, pola tylko do odczytu w adminie, testy (`test_payments.py`)
- [x] 111. Ciemny motyw publicznych stron (G19): `theme.html`, `stored-theme.ts`, przełącznik w `public/base.html`,
  ciemne zrzuty pulpitu
- [x] 112. Kod z maila przy przekazaniu mieszkania (G20): `transfer-code/`, `transfer_code.*.txt`, `MailCodeDialog.vue`
  w `TransferPanel.vue`, testy (`test_transfer.py`)
- [x] 113. Zamykanie roku zakupów (G21): `expenses.services.remind` w `send_reminders`, `EXPENSES_YEAR`,
  `Apartment.purchases_closed_year`, `AuditEntry.actor` puste = aplikacja, testy (`test_year.py`)
- [ ] 101. [user] klucze Google są na serwerze; zostaje adres powrotu `https://mieszkownik.pl/auth/google` w Google
  Cloud, bo teraz Google odmawia (`redirect_uri_mismatch`; README, „Serwer”, krok 10)
- [ ] 102. [user] `init_dev_env.py --example`, commit, deploy i próba na telefonie (Android, iPhone, też
  z zainstalowanej aplikacji)
- [ ] 104. [user] klucze Turnstile są na serwerze i pole się pokazuje; zostaje próbna rejestracja
