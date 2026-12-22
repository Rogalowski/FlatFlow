---
inclusion: always
---

## Nie dotykaj indeksu gita

Staging i historia należą do usera: sam stage'uje i commituje.

- NIE uruchamiaj `git add`, `git restore --staged`, `git reset`, `git commit`, `git stash` ani
  niczego, co zmienia indeks lub historię, chyba że user o to wprost prosi w tej wiadomości
  (reguły uprawnień i tak pytają o te komendy).
- Gdy stan indeksu wygląda na nieoczekiwany lub ryzykowny (np. plik `MM` po cofnięciu zmiany),
  powiedz to i stop — nie „naprawiaj”.
- Cofnięcie zmiany = edycja pliku, nie operacja na indeksie.
- Czytanie jest bezpieczne: `git status`, `git diff`, `git diff --cached`; `git diff HEAD` pokazuje
  całą zmianę niezależnie od stagingu.
- Repozytorium jeszcze nie jest zainicjalizowane (`git init` robi user). Do tego czasu stan pracy
  opisuje `tasks.md` etapu.
