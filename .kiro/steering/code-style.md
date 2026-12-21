---
inclusion: always
---

## YAGNI i minimalizm

Najprostsze rozwiązanie spełniające wymaganie — nic ponad to.

1. Zanim napiszesz kod, sprawdź, czy wystarczy konfiguracja, istniejąca funkcja albo zmiana logiki.
2. Natywne API platformy przed bibliotekami (Python: `pathlib`, `dataclasses`, `decimal`,
   `secrets`, `hashlib`; Django: walidatory, `transaction.atomic`, `TextChoices`; przeglądarka:
   `<dialog>`, `fetch`, `Intl`).
3. Bez nowych zależności, jeśli nie są konieczne (`tech.md`, Zależności).
4. Zero zbędnej architektury: bez dodatkowych warstw, klas, wrapperów, helperów „na zapas”.
5. Komentarz tylko tam, gdzie kod sam się nie tłumaczy. Klasa ma krótki docstring z celem i
   publicznym interfejsem.
6. Bez kodu „na przyszłość”: pole, endpoint lub przypadek brzegowy, którego nie wymaga bieżący etap,
   czeka na swój etap.

## Wymagania i interpretacja

- Nie dopowiadaj wymagań. Gdy specyfikacja dopuszcza więcej niż jedno odczytanie albo milczy,
  zapytaj albo zweryfikuj na danych (arkusz, specyfikacja, istniejący kod); przyjęte założenie zapisz
  w `design.md` etapu i powiedz o nim w podsumowaniu.
- Przed implementacją wykonaj kontrole z `research-first.md`.

## Backend (Django + Ninja)

- Układ aplikacji: `apps/<app>/{models,schemas,services,api,admin}.py` + `tests/`. Logika biznesowa w
  `services.py` (albo `services/` gdy plików jest więcej, np. `apps/utilities/services/calculator.py`),
  endpointy w `api.py` są cienkie: uprawnienia, wywołanie serwisu, odpowiedź.
- Każdy endpoint mieszkania zaczyna od `get_membership` / `require_owner` z
  `apps/apartments/access.py`; obiekt pobieraj zawsze przez filtr `apartment=...`, nigdy samym `pk`.
- Błąd domenowy: `raise ApiError(status, "kod_bledu", "opis po angielsku")` z `apps/core/errors.py`;
  odpowiedź `{"code": ..., "detail": ...}`. Kody są kontraktem z frontendem: nie zmieniaj istniejących.
- Kwoty i wagi: `DecimalField(max_digits, decimal_places)` jak w specyfikacji; w schematach
  `Annotated[Decimal, Field(max_digits=..., decimal_places=...)]`; nigdy `float()`.
- Zapisy obejmujące kilka wierszy w `transaction.atomic()`.
- Komentarze, docstringi i komunikaty `detail` po angielsku; teksty dla użytkownika (maile,
  powiadomienia, PDF) w PL i EN.
- Typy: mypy strict przechodzi bez `# type: ignore`, chyba że stub biblioteki jest błędny (wtedy z
  kodem błędu i powodem w komentarzu).
- Format i lint: ruff (`backend/pyproject.toml`); migracje są wyłączone z lintu.
