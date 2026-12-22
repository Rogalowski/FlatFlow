---
inclusion: auto
name: subagents
description: "Delegating FlatFlow work to sub-agents - flatflow-review for reviews (read-only, skill code-review), context-gatherer for read-only investigation, general-task-execution for other delegated work; how to write a self-contained sub-agent prompt and verify the findings. Use before calling invoke_sub_agent."
---

## Który sub-agent

| Agent | Kiedy |
|---|---|
| `flatflow-review` | review zmian (skill `code-review`); tylko odczyt, prompt `.kiro/prompts/flatflow-review.md` |
| `context-gatherer` | dochodzenie w kodzie bez zmian (gdzie co jest czytane, jak płynie przepływ) |
| `general-task-execution` | inna delegowana praca z pełnymi narzędziami; fallback, gdy `flatflow-review` wróci pusty |

Sub-agenci dostają steering sami; zadania już nie. Wywołanie, które wróciło puste, powtórz raz
krótszym promptem albo zrób pracę sam — nigdy w pętli.

Nowy agent w `.kiro/agents/` jest widoczny dopiero w nowej sesji kiro-cli. Bez reguły
`subagent allow` w `~/.kiro/settings/permissions.yaml` każde wywołanie pyta o zgodę
(`kiro-config.md`).

## Prompt dla sub-agenta

Wskazanie pliku „przeczytaj i wykonaj” nie działa (w candi zwracało pusty wynik): wpisz treść
zadania w prompt.

1. „Tylko odczyt — NIE modyfikuj plików”, jeśli to nie zadanie z zapisem.
2. Konkretne ścieżki plików, nie temat do eksploracji.
3. Fakty domenowe, których nie wywnioskuje (rola Owner/Participant, który niezmiennik dotyczy zmiany).
4. Co już sprawdzono (komendy i wyniki), żeby tego nie powtarzał.
5. Format: jedna linia na uwagę `plik:linia | problem | skutek | pewność`.
6. „Jeśli nic nie znajdziesz, napisz BRAK UWAG”.
7. Bez zgadywania: niepewne oznacz niską pewnością i powodem.

## Wyniki to tropy

Przed zmianą kodu przeczytaj wskazane miejsce sam. W podsumowaniu napisz, które uwagi
potwierdziłeś, a które odrzuciłeś i dlaczego.
