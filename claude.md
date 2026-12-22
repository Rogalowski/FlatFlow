# CLAUDE.md — FlatFlow

## 1. Przegląd projektu

**Kwaternik** (nazwa dla użytkownika i domena, od Etapu 12; repo, baza i serwer: nazwa kodowa **FlatFlow**) to dwujęzyczna (PL/EN) aplikacja webowa do zarządzania mediami, najmem, wspólnymi zakupami domowymi, kalendarzem sprzątania i serwisem w jednym lub wielu mieszkaniach.

* **Źródła prawdy w repozytorium:**
  * `FlatFlow_Specyfikacja_Final.docx` (v3.1) — pełna specyfikacja modeli, API, UI, powiadomień i testów.
  * `NaKrzywka_Wydatki_Sprzątanko.xlsx` — arkusz źródłowy do seedu za 2026 r. (Styczeń–Listopad, **bez Grudnia**).
  * `DEPLOYMENT_OUTLINE.md` — wstępny zarys deploymentu oraz skryptów utrzymaniowych i aktualizacji paczek (wzorowany na projekcie Imponderium).
* **Model wdrożenia:** Multi-tenant od dnia 1 (wszystkie zasoby izolowane po `Apartment`). Start w trybie prywatnym (`ALLOW_PUBLIC_SIGNUP=False` w `.env`).

---

## 2. Stack — decyzje

Biblioteki i wersje: `backend/requirements*.txt`, `frontend/package.json`.

* **Backend:** Django 6.1 (decyzja z 19.12.2026; specyfikacja: 5.x), API wyłącznie w **Django Ninja**, PostgreSQL 16 (dev: `docker-compose.yml`).
* **Frontend:** wyłącznie pnpm (nie npm ani yarn). Własne komponenty w `frontend/src/components/ui/`, bez biblioteki UI (PrimeVue i shadcn-vue ze specyfikacji nie są zależnościami).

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

## 6. Plan i etapy

Pracuj etapami. Plan, decyzje i zadania każdego etapu: `.kiro/specs/`; obowiązkowe testy ze specyfikacji: `.kiro/steering/testing.md`.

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

---

## 8. Pluginy i skille Claude Code

Pełna lista, wersje i instalacja: `.claude/agents-and-plugins.md`.

* **`/review-ff`** — po skończonym zadaniu lub etapie, gdy bramki są zielone, a przed propozycją commita. Uwagi recenzenta to tropy: każdą sprawdź w kodzie, zanim coś zmienisz.
* **`/owasp-security`** — przy zmianach w logowaniu, uprawnieniach, danych od użytkownika i konfiguracji.
* **`/diagnose`** — problemy na serwerze (`ssh flatflow`): tylko odczyt, każda naprawa po osobnej zgodzie.
* **Nowe widoki i większe zmiany UI:**
  1. Przed kodem użyj `ui-ux-pro-max` i `frontend-design`. Tokeny, fonty i Light Mode z §3 pkt 7 mają pierwszeństwo przed ich propozycjami.
  2. Wzorce komponentów sprawdzaj w MCP `shadcn-vue` i przenoś do własnych `Ui*`. `shadcn-vue init` i `add` tylko po zgodzie (zmieniają `main.css` i zależności).
  3. Ikony: najpierw `@lucide/vue`, potem MCP `iconify`. Zdjęcia: MCP `pixabay`, plik zapisz w repo (CSP blokuje obrazy i fonty z obcych adresów).
  4. Po zmianie obejrzyj widok przez MCP `playwright` na 1440 px i 390 px. Przed deployem: `/web-design-guidelines`.
* **Pluginy `trailofbits`** (audyty bezpieczeństwa, na żądanie): `insecure-defaults`, `sharp-edges`, `differential-review`, `supply-chain-risk-auditor`, `audit-context-building`.
* **Audyt skilli i pluginów** — przed instalacją z zewnątrz i po zmianie w `.claude/skills/`: przeczytaj kod, potem SkillSpector (lokalnie) i Snyk (`snyk agent-scan`, wysyła treść do chmury, zawsze ze ścieżką). Polecenia i pułapki: sekcja 5 w `.claude/agents-and-plugins.md`. Kod wyjścia 0 ze Snyka nie znaczy „czysto”.
