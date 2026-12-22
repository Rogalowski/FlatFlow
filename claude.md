# CLAUDE.md — FlatFlow

## 1. Przegląd projektu

**FlatFlow** to dwujęzyczna (PL/EN) aplikacja webowa do zarządzania mediami, najmem, wspólnymi zakupami domowymi, kalendarzem sprzątania i serwisem w jednym lub wielu mieszkaniach.

* **Źródła prawdy w repozytorium:**
  * `FlatFlow_Specyfikacja_Final.docx` (v3.1) — pełna specyfikacja modeli, API, UI, powiadomień i testów.
  * `NaKrzywka_Wydatki_Sprzątanko (1).xlsx` — arkusz źródłowy do seedu za 2026 r. (Styczeń–Listopad, **bez Grudnia**).
  * `DEPLOYMENT_OUTLINE.md` — wstępny zarys deploymentu oraz skryptów utrzymaniowych i aktualizacji paczek (wzorowany na projekcie Imponderium).
* **Model wdrożenia:** Multi-tenant od dnia 1 (wszystkie zasoby izolowane po `Apartment`). Start w trybie prywatnym (`ALLOW_PUBLIC_SIGNUP=False` w `.env`).

---

## 2. Stack technologiczny i struktura monorepo

* **Backend (`/backend`):** Python 3.15 (lokalnie 3.15.3), Django 6.1 (decyzja z 19.12.2026; specyfikacja: 5.x), **Django Ninja** (Pydantic v2, natywne OpenAPI 3), PostgreSQL 16, WeasyPrint (PDF), `segno` / `qrcode` (QR ZBP), `openpyxl` (seed 2026), `pytest` + `pytest-django`, `ruff`, `mypy`.
* **Frontend (`/frontend`):** Node 26 (lokalnie 26.15.1), pnpm 12.30.1 (`packageManager`; nie npm ani yarn), Vue 3 (`<script setup lang="ts">`), TypeScript, Vite, Pinia, Vue Router, `vue-i18n` (PL/EN), Tailwind CSS + PrimeVue (lub shadcn-vue), Lucide Icons, Chart.js (`vue-chartjs`), `openapi-typescript`, `vitest`.
* **Infra (dev):** `docker-compose.yml` (PostgreSQL 16).

---

## 3. Twarde zasady inżynieryjne (NON-NEGOTIABLE)

1. **Zero `float` w finansach i licznikach:** Wszystkie kwoty, stawki taryfowe, wagi pokoi, metraże i stany liczników używają wyłącznie `DecimalField` (PostgreSQL `NUMERIC`) i Python `decimal.Decimal`.
2. **Zaokrąglenia groszowe:** Przy podziale kosztów między lokatorów stosuj *Largest Remainder Method*, aby suma udziałów zawsze równała się `Brutto` co do `0.01 zł`.
3. **Izolacja danych (`Apartment`):** Każdy endpoint musi weryfikować przynależność użytkownika do danego mieszkania oraz jego rolę (`Owner` vs `Participant`). Brak IDOR.
4. **Bezpieczeństwo i sekrety:** Nigdy nie commituj `.env`, kluczy ani haseł. Tokeny Magic Link zapisuj w bazie wyłącznie jako hash SHA-256 (jednorazowe, TTL 15 min login / 24h invite) z rate-limitingiem na `/api/auth/request-link/`.
5. **Kontrakt API:** Backend używa wyłącznie **Django Ninja** (nie DRF). Po każdej zmianie schematów API regeneruj typy TypeScript po stronie frontendu (`openapi-typescript`).
6. **Dwujęzyczność (PL/EN):** Żadnych zahardkodowanych polskich stringów w komponentach Vue — wszystko przez `vue-i18n`. Powiadomienia, maile i PDF renderuj w `User.preferred_language`.
7. **UI — wyłącznie Light Mode (Biophilic Modern):** Trzymaj się tokenów ze specyfikacji: Canvas `#F7F9F8`, Surface `#FFFFFF`, Border `#E2E8E5`, Primary Forest `#1B4332`, Botanical Sage `#2D6A4F`, Leaf Tint `#E8F3EE`, Charcoal Ink `#111815`, Architectural Gray `#5C6B64`, Amber `#D97706`, Red `#DC2626`. Liczby w tabelach zawsze z `tabular-nums`.

---

## 4. Kluczowe niezmienniki domenowe

* **Dwie odrębne listy finansowe:** Media/Najem (edytuje tylko `Owner`, `Participant` ma podgląd) oraz Wspólne zakupy domowe (`SharedExpense`, dodają wszyscy aktywni) nigdy nie mieszają się w jednym saldzie.
* **Właściciel jako mieszkaniec:** `Owner` może mieć aktywny rekord `Tenancy` z rolą `OWNER_RESIDENT` (wlicza się do mediów, zakupów i sprzątania) lub zarządzać lokalem z zewnątrz (bez `Tenancy`).
* **Rotacja bez usuwania + odcięcie dostępu:** Nigdy nie usuwaj lokatorów — archiwizuj `Tenancy` (`end_date`, `status=ARCHIVED`). Flaga `access_revoked=True` natychmiast zwraca `403` i blokuje Magic Link dla byłego lokatora.
* **Pusty pokój (wakat):** Pusty pokój nie obciąża właściciela. Koszty mediów dzielą się wyłącznie między aktywne `Tenancy`; dla mediów metrażowych (`BY_ROOM_WEIGHT`) wagi aktywnych pokoi są automatycznie normalizowane do `1.0000` (zapis w `effective_weight_snapshot`).
* **Opt-out mediów (`TenancyUtilityExclusion`):** Np. rezygnacja z Internetu / Wi-Fi daje `0.00 zł` dla wykluczonej osoby, a koszt dzieli się na pozostałych korzystających.
* **Podokresy i luka licznikowa:** Brak `unique(apartment, year, month)` na `BillingPeriod` — miesiąc może mieć podokresy (np. wyprowadzka w połowie miesiąca). Pole `value_before` na `MeterReading` podpowiada się automatycznie, ale **musi pozostać edytowalne** (miękkie ostrzeżenie przy luce, np. marzec → kwiecień 2026).
* **Opcjonalny najem i wpłaty częściowe:** `BillingPeriod.include_rent` (domyślnie `False`) włącza proporcjonalny czynsz z `Tenancy.monthly_rent`. Publikacja ustawia `due_date = +7 dni`. Model `SharePayment` obsługuje wpłaty częściowe (`UNPAID` → `PARTIAL` → `PAID`), a kod QR ZBP generuje się na `remaining_amount`.
* **Zakupy domowe:** Obsługa wyrównania startowego przy wprowadzce (`JOIN_EQUALIZATION`) oraz przeniesienia różnic sald na nowy rok (`YEAR_ROLLOVER`).
* **Kalendarz sprzątania:** Tygodniowy (pon–nd), `assigned_date=None` oznacza cały tydzień, konkretna data przypisuje zadanie do wybranego dnia (1 lub wiele osób). Zamiany (`CleaningSwapRequest`) wymagają potwierdzenia drugiej osoby (In-App + Email).

---

## 5. Komendy i bramki weryfikacyjne

Po każdej istotnej zmianie uruchamiaj deterministyczne testy przed przejściem dalej:

```bash
# Backend
cd backend
ruff check .
mypy .
pytest

# Seed 2026 (musi być idempotentny)
python manage.py seed_2026 --owner-email ty@example.com

# Frontend
cd frontend
pnpm check   # vue-tsc, eslint, vitest, zgodność typów API
pnpm build
```

---

## 6. Plan realizacji (pracuj etapami)

Realizuj projekt ściśle w poniższej kolejności. Po zakończeniu każdego etapu uruchom wszystkie testy i podsumuj wynik przed przejściem do kolejnego:

1. **Etap 1 — Fundament, Auth, i18n i Lokale:** Monorepo, Docker Compose (Postgres), Django 5 + Django Ninja, Magic Link (rate-limited, w `DEBUG=True` link w konsoli) + `ALLOW_PUBLIC_SIGNUP`, modele `User`, `Apartment`, `Room`, `Tenancy` (`replace`, `access_revoked`), `TenancyUtilityExclusion`, testy uprawnień i Test 5.
2. **Etap 2 — Silnik mediów, Wpłaty, Podokresy i Seed 2026:** Modele taryf/liczników/okresów/wpłat (`SharePayment`), kalkulator `Decimal` w `apps/utilities/services/calculator.py`, klonowanie taryf, komenda `seed_2026` (Sty–Lis 2026, **bez Grudnia**, 2 osobne wodomierze, luka marzec→kwiecień). Wymagane przejście Testów 1–4 i Testu 6 (regresja 11 mies. z tolerancją `<= 0.02 zł`).
3. **Etap 3 — Zakupy, Sprzątanie, Powiadomienia, PDF/QR, Wykresy:** `SharedExpense` (`equalize-join`, `rollover-year`), `CleaningDutyType/Slot/Assignment` + `CleaningSwapRequest`, `MaintenanceItem`, `Notification` (In-App + Email PL/EN), cron `send_reminders`, PDF WeasyPrint + QR ZBP, endpoint analityki. Wymagane przejście Testów 7–9.
4. **Etap 4 — Frontend Vue 3 + Biophilic Light UI (PL/EN):** Setup Vite + Vue 3 + TS + Pinia + `vue-i18n` + Tailwind + PrimeVue + Chart.js + wygenerowane typy OpenAPI. Implementacja wszystkich 7 widoków (desktop + mobile bottom nav).
5. **Etap 5 — Testy E2E i przygotowanie pod VPS:** Smoke-testy przepływu Owner/Participant (w tym ręczne dodanie Grudnia 2026), konfiguracja Nginx/Gunicorn/systemd/cron.

---

## 7. Graphify (graf wiedzy o kodzie)

Przy pytaniach o architekturę i zależności **zacznij od graphify**, nie od grepa (przypomina o tym hook `.claude/hooks/graphify-nudge.cjs`; dotyczy też subagentów). Pytaj po angielsku, słowami z kodu:

```bash
graphify query "<question>"
graphify explain "<symbol>"
graphify path "<A>" "<B>"
graphify affected "<symbol>"   # kto zależy od symbolu — przed jego zmianą
```

* Graf (`graphify-out/graph.json` + nazwy społeczności, tylko kod) jest w gicie. Hook pre-commit (`scripts/git-hooks/pre-commit`) przebudowuje go przy commicie z kodem i dodaje do commita.
* Ręcznie zawsze `PYTHONHASHSEED=0 graphify update .`; nazwy społeczności: `PYTHONHASHSEED=0 graphify label . --backend=claude-cli`.
* Nie uruchamiaj `graphify hook install` (przywraca przyrostowy `post-commit`, który daje inny graf).
* Instalacja, diagnostyka, wyłączanie: `GRAPHIFY.md`.
