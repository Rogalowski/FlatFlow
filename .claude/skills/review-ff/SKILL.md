---
name: review-ff
description: >
  Przegląd kodu FlatFlow po implementacji: zbiera zmiany, intencję i wyniki bramek, deleguje
  recenzję read-only do agenta review-ff, a potem weryfikuje każdą uwagę w kodzie, zanim
  cokolwiek zmieni. Używaj po skończonym zadaniu lub etapie, przed propozycją commita, oraz gdy
  użytkownik prosi o „review” / przegląd zmian — w tym repo zamiast ogólnego /code-review.
---

<!-- Odpowiednik /review-im z Imponderium. Kryteria: .kiro/prompts/flatflow-review.md (wspólne z Kiro). -->

# /review-ff — przegląd zmian przez recenzenta

Uruchamiaj, gdy bramki z `CLAUDE.md` §5 są zielone. Nie dla zmian samej dokumentacji ani literówek.

## 1. Zbierz kontekst

Recenzent nie zna rozmowy. Ustal: zmienione pliki (`git status --short`), intencję zmiany,
wyniki bramek i fakty domenowe, których nie wyczyta z kodu.

## 2. Uruchom recenzenta

Narzędzie Agent, `subagent_type: review-ff`:

```
Repo: <ścieżka>. Tylko odczyt — NIE modyfikuj plików ani indeksu gita.

Przejrzyj niezacommitowane zmiany: `git status --short`, potem `git diff HEAD`
(samo `git diff` pomija staged); nowe pliki (??) przeczytaj w całości.

Zmienione pliki: <konkretne ścieżki>
Intencja zmiany: <jeden akapit>
Już sprawdzone (nie powtarzaj): <polecenia i wyniki>
Fakty domenowe: <to, czego nie wyczyta z kodu>
Szczególnie sprawdź: <opcjonalnie 1–3 ryzyka, najlepiej jako pytania zamknięte>
```

Mała zmiana (kilka linii, jeden plik): zamiast pełnego przeglądu zadaj 2–3 pytania zamknięte
z prośbą o `plik:linia` jako dowód.

Gdy odpowiedź wróci pusta, skróć polecenie i spróbuj jeszcze **raz**; potem zrób przegląd sam
według `.kiro/prompts/flatflow-review.md`.

## 3. Zweryfikuj uwagi

Uwagi to tropy, nie wnioski. Każdą sprawdź w kodzie i u konsumentów (`graphify affected`):

- **potwierdzona, w zakresie zadania** → popraw i uruchom ponownie bramki,
- **potwierdzona, poza zakresem** → nie poprawiaj po cichu, zgłoś jako ⚠️ do decyzji,
- **odrzucona** → podaj powód,
- **niepewna** → rozstrzygnij krótkim testem albo pytaniem do użytkownika.

## 4. Raport

W podsumowaniu zadania podaj werdykt, uwagi poprawione, odrzucone (z powodem) i ⚠️ do decyzji.
Dopiero potem proponuj commit.
