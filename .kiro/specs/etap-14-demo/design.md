# Etap 14 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Kopia demo | `apps/demo/models.py` | `DemoCopy` (sieć IP, liczba zmian, koniec), `User.demo` wskazuje kopię; migracje `demo/0001`, `accounts/0008` |
| Trzy mieszkania | `apps/demo/sample.py` | `Sample`: wspólny kod dla demo i `seed_dev`, teksty po polsku ze słownikiem na angielski |
| Start, limity, usuwanie | `apps/demo/services.py`, komenda `prune_demo` | `start()`, `spend()`, `end()`, `prune()`; `prune_demo` w timerze przypomnień |
| Sesja | `config/api.py` (`AccountAuth`), `POST /api/auth/demo/`, `logout/` | sesja kończy się razem z kopią; wylogowanie usuwa kopię |
| Frontend | `views/DemoView.vue`, `components/DemoBanner.vue` | strona `/demo` z opisem i przyciskiem, pasek z końcem demo |

## Decyzje i założenia

Status: **U** uzgodnione z userem, **P** propozycja do potwierdzenia.

| ID | Decyzja | Status |
|---|---|---|
| E1 | Demo publiczne, bez e-maila, osobna kopia dla każdego, znika po 24 godzinach | U |
| E2 | Włącznik `ALLOW_DEMO` w `.env`, domyślnie wyłączony | P |
| E3 | Przycisk prowadzi na stronę `/demo`, a kopię tworzy dopiero kliknięcie „Rozpocznij demo”. Strona mówi, co się stanie z danymi, a roboty wyszukiwarek nie zakładają kopii | P |
| E4 | W demo nie działają: zdjęcie mieszkania, Telegram, WhatsApp, przekazanie mieszkania, ponowne zaproszenie i usunięcie konta (403 `demo_unavailable`, w widoku ukryte). Zdjęć nie ma, bo każdy mógłby wystawić na serwerze dowolny obraz | P |
| E5 | Osobę z e-mailem można dodać, ale adres nie jest zapisywany ani sprawdzany: dostaje zmyślony w domenie `@demo-copy.invalid` | P |
| E6 | Limity: 3 nowe kopie na 10 minut i 5 jednocześnie z jednej sieci (IPv6: /64), 50 kopii naraz na serwerze, 300 zmian i plików PDF w kopii | P |
| E7 | „Zakończ demo” usuwa kopię od razu | P |
| E8 | Demo nie wchodzi do statystyk użytkowania | P |
| E9 | Numery kont i telefonów w przykładach są nieistniejące (`PL04 0000…`, `+48 000…`), żeby nikt nie wysłał pieniędzy obcej osobie | P |
| E10 | Logo: Mieszko z dwóch domków (D13 Etapu 13): oświetlone okna to oczy, korona stoi między dachami, a wąsy są wycięte w ścianach; osoba zalogowana w demo i w `seed_demo` ma na imię Mieszko | U |
