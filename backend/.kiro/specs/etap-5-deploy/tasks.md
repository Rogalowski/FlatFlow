# Etap 5 — zadania

- [x] 1. Spec etapu (`requirements.md`, `design.md`, `tasks.md`), pytania W1–W4 do usera
- [x] 2. Ustawienia produkcyjne: HTTPS za proxy (W8), log błędów Django do journald (W9); klucze w `TEMPLATE` i profilu testów
- [x] 3. `config/checks.py`: kontrole `check --deploy` (W6) + testy
- [x] 4. `manage.py backup_alert` (W5) + testy
- [x] 5. `predeploy_check.sh` (W13), `pnpm api:check` w `pnpm check`, `deploy.sh` bez `APP_ENV` i WeasyPrint (W12); bramka 164 + 27, `predeploy_check.sh` w Git Bash zielony
- [x] 6. Link logowania na stronie w dev (W15) + `check --deploy` E006; testy backendu i frontendu
- [x] 7. WhiteNoise (W1, W16): statyka i build z gunicorna, okładki bez `DEBUG`, kolejność w `deploy.sh`; testy
- [x] 8. `manage.py smoke_live` (W7) + testy
- [x] 9. E2E Playwright (W4): Grudzień 2026 przez UI; krok `e2e` w bramce, `predeploy_check.sh`, `setup_dev.sh` (Chromium); bramka 171 + 28 + 1 E2E, `predeploy_check.sh` w Git Bash zielony
- [x] 10. [W2, W3] `deploy.sh`: `prod` (port 20264, alias `flatflow`, domena `flatflow.mikrus.dev` w `.env`), na razie bez `test`; README „Serwer (mikr.us)”
- [x] 11. Review zadań 2–9 (8/10, bloker W15), poprawki W5–W7, W15, W16; odrzucone w W17; bramka 172 + 28 + 1 E2E na PostgreSQL 19, `predeploy_check.sh` w Git Bash zielony
- [ ] 12. Po pierwszym deployu: poprawki z serwera (W19), pełna bramka, review końcowe etapu, podsumowanie
  - [x] 12.1 Przygotowanie wdrożenia Etapów 6–11: kopia bazy przed migracją (W22), `backup_alert` na starym schemacie, README „Serwer” (nowe klucze `.env`, TLS bazy, test kopii, powrót); review 8/10 poprawione; bramka 270 passed na PostgreSQL
  - [ ] 12.2 Wyniki usera z serwera (deploy Etapów 6–11, IP w `LinkRequest` → `NUM_PROXIES`, smoke po `SECURE_SSL_REDIRECT=True`, logi), poprawki, pełna bramka, review końcowe, podsumowanie
- [ ] 13. [user] Serwer: kroki roota, `backend/.env`, pierwszy `./deploy.sh prod`, `SECURE_SSL_REDIRECT`, sprawdzenie `NUM_PROXIES`, `createsuperuser`, test kopii (`backup_db.sh && restore_check.sh`)
- [ ] 14. [user] Grudzień 2026 ręcznie przez UI na produkcji (test akceptacyjny R3.2)
