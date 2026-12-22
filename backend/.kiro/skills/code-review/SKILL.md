---
name: code-review
description: "Rigorous code review of FlatFlow changes, delegated to the read-only sub-agent flatflow-review (fallback general-task-execution with the criteria pasted in). Use after finishing a task or a stage, before telling the user the work is done."
---

# Code review

Deleguj do sub-agenta `flatflow-review` (`invoke_sub_agent`, name `flatflow-review`): ma prompt
`.kiro/prompts/flatflow-review.md` (kryteria FlatFlow, Django/Ninja, Vue, format odpowiedzi),
steering i narzędzia tylko do odczytu. Prompt poniżej i tak jest potrzebny: agent wie, *jak*
recenzować, ale nie *co* się zmieniło i po co.

- Agent jest widoczny dopiero w nowej sesji kiro-cli. Jeśli wywołanie się nie uda albo wróci puste,
  raz użyj `general-task-execution` i wklej w prompt potrzebne sekcje kryteriów z
  `.kiro/prompts/flatflow-review.md` (sam odsyłacz do pliku nie działa, `subagents.md`).
- Repo bez gita: podaj pełną listę zmienionych plików.

## Szablon promptu

```
Repo root: <ścieżka>. Tylko odczyt — NIE modyfikuj plików.

Zrecenzuj zmiany. <Repo pod gitem: zacznij od `git status --short` i `git diff HEAD`.>
<Repo bez gita: zmienione pliki: <konkretne ścieżki>.>

Cel zmiany: <akapit: etap, zadania z tasks.md, decyzje z design.md, które ocenić>
Już sprawdzone: <komendy i wyniki, np. backend-gate: ruff/format/mypy 0, pytest 48 passed na SQLite>
Szczególnie sprawdź: <2–3 zamknięte pytania, np. "czy każdy endpoint w apps/apartments/api.py
woła get_membership/require_owner przed dostępem do obiektu?">

[general-task-execution] Kryteria: <wklejone sekcje z .kiro/prompts/flatflow-review.md>

Format: werdykt, blokery, optymalizacja, styl, co jest dobrze; jedna uwaga = plik:linia + opis.
Pusta sekcja: "Brak uwag".
```

## Po review

Uwagi to tropy: przeczytaj wskazany kod przed zmianą. W podsumowaniu wypisz, które uwagi
potwierdziłeś i poprawiłeś, a które odrzuciłeś i dlaczego. Po poprawkach ponownie `backend-gate`.
