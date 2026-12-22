# Etap 2 — zadania

- [x] 1. Modele: `Meter`, `TariffVersion`, `TariffComponent`, `BillingPeriod`, `UtilityEntry`, `MeterReading`, `UtilityParticipantShare`, `SharePayment` + migracja `0002_meters_tariffs_billing` + admin
- [x] 2. Kalkulator (`services/calculator.py`) + Testy 3 i 4 + testy wag (para, nakładanie pobytów), najmu, osobomiesięcy
- [x] 3. Usługi, liczniki, taryfy, klonowanie: serwisy + API + testy uprawnień
- [x] 4. Okresy, pozycje, odczyty (podpowiedź `value_before`, ostrzeżenia `reading_gap` / `tariff_not_valid`), przeliczenie, publikacja, reopen + API + Test 2
- [x] 5. Udziały i wpłaty (`shares/`, `payments/`), selektor zaległych + Test 6
- [x] 6. `seed_2026` + Test 1 (regresja 11 miesięcy: wszystkie kwoty ≤ 0,01 zł od tabeli) + idempotencja
- [x] 7. Pełna bramka na SQLite (119 passed), review `flatflow-review` (7/10), poprawki potwierdzonych uwag
- [x] 8. Decyzje usera (M1, M13, M18, M19, M26) i zgoda na Etap 3 (2026-12-19)
- [x] 9. [user] Bramka na PostgreSQL (`DATABASE_URL` w `backend/.env` na bazę `flatflow`) — od Etapu 6 każda bramka idzie na lokalnym PostgreSQL 19 (baza `flatflow`, testy na `test_flatflow`; sprawdzone 22.12.2026: `connection.vendor == "postgresql"`, `pg_version 190000`); ostatnio 269 passed
