---
inclusion: always
---

## Sprawdź grunt przed budowaniem

Przed pisaniem kodu ustal, że zadanie jest wykonalne, jeszcze niezrobione i zgodne ze źródłami.
Wyniki podaj przed implementacją; jeśli kontrola znajdzie bloker, zatrzymaj się i zgłoś go zamiast
go obchodzić.

1. **Czy to już jest?** Sprawdź `tasks.md` etapu i grepnij symbole, które zadanie by dodało. Gdy
   repo jest pod gitem: `git log --oneline -20`; tytuł commita nie dowodzi treści
   (`git show --stat <sha>`).
2. **Czy specyfikacja jest aktualna?** `docs/FlatFlow_Specyfikacja.md` jest kopią `.docx`. Hook
   SessionStart zgłasza rozjazd; wtedy skill `spec-sync` przed jakimkolwiek wnioskiem ze
   specyfikacji.
3. **Czy wymaganie jest jednoznaczne?** Specyfikacja ma przykłady oznaczone „np.” (limity,
   formaty): to wartości domyślne, nie twarde reguły. Decyzję zapisz w `design.md` etapu.
4. **Czy środowisko odpowiada kodowi?** Czerwona bramka częściej oznacza venv niezgodny z
   `requirements-lock.txt` niż zły kod: `bash scripts/predeploy_check.sh` sprawdza to pierwszym
   krokiem, ręcznie `.venv\Scripts\python.exe -m pip show <paczka>` vs lock.
5. **Nigdy nie zmieniaj venv po cichu.** Instalacja albo podbicie paczki: powiedz co i dlaczego,
   wpisz do `requirements*.txt` i locka w tej samej zmianie, uruchom pełną bramkę (`tech.md`).
6. **Kto czyta strukturę, którą rozszerzasz?** Przed dodaniem pola do modelu współdzielonego
   (np. `Tenancy`, `Room`) sprawdź, gdzie jest czytany: kalkulator mediów, seed, uprawnienia.
