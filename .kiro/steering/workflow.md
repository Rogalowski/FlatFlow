---
inclusion: always
---

# Flow pracy: etapy, zadania, bramki

Projekt powstaje w 5 etapach ze specyfikacji (§10). Kolejność jest stała; do następnego etapu
przechodzisz dopiero po zielonej bramce, review i zgodzie usera.

## Spec etapu (`.kiro/specs/etap-N-<nazwa>/`)

| Plik | Treść |
|---|---|
| `requirements.md` | wymagania etapu z odwołaniem do sekcji specyfikacji, kryteria akceptacji |
| `design.md` | modele, endpointy, przepływy, **decyzje i założenia** (z datą i statusem: uzgodnione z userem / do potwierdzenia) |
| `tasks.md` | lista zadań `- [ ]` / `- [x]`; hook SessionStart pokazuje postęp i następne zadanie |

Nowy etap: najpierw `requirements.md` i `design.md` ze specyfikacji, potem `tasks.md` i kod.
Decyzję, bez której nie da się sensownie zacząć, zadaj userowi przed kodem; pozostałe zapisz w
`design.md` ze statusem P (do potwierdzenia) albo Q (pytanie otwarte) i wymień w podsumowaniu.

## Jedno zadanie

1. Kontrole z `research-first.md` (czy już jest, czy spec aktualny, czy jednoznaczne).
2. Implementacja w zakresie zadania (`code-style.md`). Migracje generuje `makemigrations`; przejrzyj plik.
3. Testy zadania (wczytaj `testing.md`), potem skill `backend-gate` na zmienionej aplikacji.
4. `- [x]` w `tasks.md` dopiero po zielonej bramce. Nowa decyzja lub odstępstwo od specyfikacji →
   wpis w `design.md`.

## Koniec etapu

1. Pełna bramka (`backend-gate` bez argumentów; od Etapu 4 też frontend). Testy na PostgreSQL —
   wynik na SQLite to tylko podgląd (`testing.md`).
2. Review: skill `code-review` (agent `flatflow-review`); potwierdzone uwagi popraw, odrzucone
   wypisz z powodem.
3. Podsumowanie dla usera: co powstało, wynik bramki (liczby), decyzje do potwierdzenia, co dalej.
4. Czekaj na „ok” usera przed kolejnym etapem.

## Pytania

Pytaj, gdy decyzja jest kosztowna do odwrócenia (model danych, kontrakt API, zależność,
bezpieczeństwo) albo specyfikacja się rozjeżdża. Drobne decyzje podejmij sam, zapisz w `design.md`
jako „do potwierdzenia” i wymień w podsumowaniu.
