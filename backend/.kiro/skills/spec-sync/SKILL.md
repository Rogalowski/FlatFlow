---
name: spec-sync
description: "Regenerates docs/FlatFlow_Specyfikacja.md from FlatFlow_Specyfikacja_Final.docx (stdlib converter, tables as Markdown) and reports what changed in the requirements. Use when the SessionStart hook says the copy is stale, or after the user replaces the .docx."
---

# Spec sync

Z korzenia repo:

```powershell
Copy-Item docs\FlatFlow_Specyfikacja.md $env:TEMP\ff_spec_old.md
backend\.venv\Scripts\python.exe .kiro\skills\spec-sync\scripts\docx_to_md.py FlatFlow_Specyfikacja_Final.docx docs\FlatFlow_Specyfikacja.md
git diff --no-index --stat $env:TEMP\ff_spec_old.md docs\FlatFlow_Specyfikacja.md
```

(Pierwsza komenda pomija się, gdy kopii jeszcze nie ma; `git diff --no-index` działa także bez
repozytorium, jego „Exit Code: 1” oznacza tylko, że są różnice.)

Potem:

1. Przeczytaj różnice (`git diff --no-index <stara> <nowa>`) i wypisz userowi zmienione wymagania
   (sekcja, było → jest).
2. Sprawdź, czy dotykają bieżącego lub zamkniętego etapu (`.kiro/specs/etap-*/requirements.md` i
   `design.md`). Jeśli tak — zaproponuj aktualizację spec etapu i zadań; nie zmieniaj kodu bez
   zgody usera.
3. Zmiana nazwy pliku arkusza, wersji specyfikacji albo zasad z `product.md` → zaktualizuj
   `product.md`.

Konwerter (`scripts/docx_to_md.py`) czyta tylko `word/document.xml`: akapity, listy, tabele
(komórki łączone `<br>`), ramki z wieloliniowym tekstem jako bloki `text`. Nagłówki rozpoznaje po
pogrubieniu (specyfikacja nie używa stylów nagłówków). Nagłówek pliku wynikowego zawiera SHA-256
źródła, który porównuje hook SessionStart.
