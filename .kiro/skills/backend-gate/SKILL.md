---
name: backend-gate
description: "Runs the FlatFlow quality gate - backend: ruff check, ruff format --check, mypy (strict), pytest; frontend (from stage 4): pnpm check (vue-tsc, eslint, vitest, api:check) and pnpm build; e2e (stage 5): the Playwright browser test on that build (pytest -m e2e) - and reports each step's real exit code and summary, with the full log as UTF-8 in %TEMP%. Use whenever backend or frontend code or tests changed: one app's tests, one step, or the full gate before closing a task or stage. Supports an interim SQLite run while local PostgreSQL is not available."
---

# Bramka (backend + frontend + E2E)

Z korzenia repo:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .kiro\skills\backend-gate\scripts\run_gate.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .kiro\skills\backend-gate\scripts\run_gate.ps1 -Steps pytest -PytestArgs apps/accounts
powershell -NoProfile -ExecutionPolicy Bypass -File .kiro\skills\backend-gate\scripts\run_gate.ps1 -Steps ruff,format,mypy
powershell -NoProfile -ExecutionPolicy Bypass -File .kiro\skills\backend-gate\scripts\run_gate.ps1 -Steps frontend,e2e
powershell -NoProfile -ExecutionPolicy Bypass -File .kiro\skills\backend-gate\scripts\run_gate.ps1 -Sqlite
```

Kroki: `ruff`, `format`, `mypy`, `pytest` (cwd `backend`), `frontend` (cwd `frontend`:
`pnpm check && pnpm build`) i `e2e` (cwd `backend`: `pytest -m e2e e2e`, Playwright na buildzie z
kroku `frontend`, więc po nim). Bez `-Steps` idą wszystkie. Dla każdego kroku skrypt wypisuje
`== <krok> : exit <kod>` i podsumowanie (przy błędzie 25 ostatnich linii), na końcu `gate exit <kod>`
i bazę, na której szły testy. Pełny log: `%TEMP%\flatflow-gate.log` (przeczytaj go narzędziem read
przy tracebacku).

- `-Sqlite` ustawia `DATABASE_URL` na plik SQLite w `%TEMP%` tylko dla tego procesu. To podgląd,
  dopóki lokalny PostgreSQL nie działa: zadanie i etap zamyka zielony wynik na PostgreSQL
  (`testing.md`). W podsumowaniu napisz, na której bazie przeszły testy.
- Bez `-Sqlite` pytest bierze `DATABASE_URL` z `backend/.env` (albo ze środowiska procesu).
- Poprawki formatowania: `.venv\Scripts\python.exe -m ruff format .` i
  `.venv\Scripts\python.exe -m ruff check --fix .` (cwd `backend`), potem bramka jeszcze raz.
- Po zmianie schematów API test `config/tests/test_frontend.py` jest czerwony, dopóki nie
  uruchomisz `manage.py export_openapi` (cwd `backend`) i `pnpm api:types` (cwd `frontend`).
- `e2e` potrzebuje Chromium Playwrighta (raz: `.venv\Scripts\python.exe -m playwright install
  chromium`, cwd `backend`; robi to też `setup_dev.sh`) i aktualnego `frontend/dist`: sam krok
  `e2e` po zmianie frontendu uruchamiaj razem z `frontend`.

Dlaczego skrypt, a nie gołe komendy (`tech.md`, Shell): PowerShell 5.1 zamienia linie stderr w
błędy i raportuje „Exit Code: 1” przy zielonym przebiegu, `>` pisze UTF-16, a przepuszczanie
wyjścia Pythona przez `Select-String` zawiesza shell. Skrypt idzie przez `cmd /c` z `PYTHONUTF8=1`.

Przed wnioskiem z czerwonego wyniku porównaj venv z lockiem (`research-first.md` §4), a
`frontend/node_modules` z `pnpm-lock.yaml` (`pnpm install --frozen-lockfile`).
