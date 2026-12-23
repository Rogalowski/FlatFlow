# Etap 14 — zadania

- [x] 68. `apps/demo`: model, trzy mieszkania PL / EN wspólne z `seed_dev`, start, limity, usuwanie
- [x] 69. Blokady: e-maile, zaproszenia, kanały, zdjęcia, przekazanie, statystyki; testy HTTP
- [x] 70. Frontend: `/demo`, pasek, logowanie, ustawienia; strona główna i polityka PL / EN
- [x] 71. `/owasp-security`, pełna bramka, E2E, widoki w obu motywach (1440 px, 390 px), `/review-ff`
- [ ] 72. [user] zapora na port gunicorna (S2 w `docs/SECURITY_AUDIT.md`), `ALLOW_DEMO=True` w `.env`, `.env.example` od nowa, deploy z migracjami; po deployu zmierzyć czas „Rozpocznij demo” (ok. 1800 zapytań do zdalnej bazy)
- [x] 73. Po etapie: równe logo (dwa domki na siatce 40×32, `scripts/brand_images.py`) z ikoną karty na każdej stronie, nowe kosze (`TileArt`, `WasteName`), kontakt: `CONTACT_EMAIL`, sekcja i stopka stron publicznych, formularz `POST /api/contact/` w menu i w „Moje konto”; tam też rola w każdym mieszkaniu (`RolesPanel`); szkic wiadomości zostaje w karcie przeglądarki; historia zmian (`AuditPanel`): wpis w jednej linii
