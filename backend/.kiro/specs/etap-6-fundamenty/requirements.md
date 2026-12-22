# Etap 6 — poprawki, dziennik zmian, powiadomienia, taryfy: wymagania

Źródło: rozmowa z userem (grudzień 2026, plan „Etapy 6–9”, polecenie „start”), praca ponad
specyfikację `docs/FlatFlow_Specyfikacja.md` (§3 role, §4.2 taryfy, §4.3 serwis i powiadomienia,
§6 powiadomienia). Etap 5 ma otwarte zadania 12–14 (serwer); Etap 6 startuje za zgodą usera
(U, 2026-12-21), bo nie zależy od serwera.

Tryb pracy (user, „start”): wszystkie zadania etapów 6–9 bez pytań w trakcie; wątpliwości
rozstrzyga agent (z pomocą sub-agentów) i zapisuje w `design.md` jako P, pytania Q zbiera na
koniec całości. Reguła „czekaj na ok przed kolejnym etapem” jest na ten pakiet zawieszona.

## R1. Rejestracja

- R1.1 Przy `ALLOW_PUBLIC_SIGNUP=True` konto z publicznej rejestracji widzi „Nowe mieszkanie” i
  zakłada pierwsze mieszkanie (dziś SPA chowa przycisk: `stores/session.ts` pomija flagę).
- R1.2 O tym, czy użytkownik może założyć mieszkanie, decyduje jedna reguła w backendzie; SPA
  czyta wynik z `/api/auth/me/`.

## R2. Potwierdzenia i historia zmian (Serwis, Zakupy)

- R2.1 Przyciski akcji na kartach pytają o potwierdzenie i blokują podwójne kliknięcie: „Zrobione
  dziś” (nazwa pozycji i data), „Usuń” w Zakupach (opis i kwota), „Usuń” w Serwisie (jak dziś).
- R2.2 Wspólny dziennik zmian (nowa aplikacja `audit`): kto, kiedy, co zrobił, stara i nowa
  wartość pól; także wpis po usunięciu pozycji. Na start Zakupy (dodanie, edycja, usunięcie,
  wyrównanie startowe, przeniesienie roku) i Serwis (dodanie, edycja, usunięcie, wykonanie).
- R2.3 W widokach Zakupów i Serwisu rozwijany panel „Historia zmian” doczytujący kolejne wpisy;
  widzi go każdy członek mieszkania. Serwis pokazuje historię wykonań (kto i kiedy).
- R2.4 Izolacja: wpisy tylko z mieszkania, którego użytkownik jest członkiem (obcy: 404).

## R3. Powiadomienia

- R3.1 Każda akcja w Zakupach i Serwisie oraz akcje w Sprzątaniu (odhaczenie, rotacja, zmiana
  przypisania, anulowanie zamiany) i zmiany mieszkańców (wprowadzka, wyprowadzka) trafiają do
  aplikacji (In-App) u wszystkich członków mieszkania poza autorem. Bez e-maila (kanały i
  preferencje: Etap 7). Rozliczenia mediów nie idą do wszystkich (kwoty prywatne).
- R3.2 Dzwonek pokazuje 5 ostatnich powiadomień i link „Pokaż wszystkie”.
- R3.3 Widok „Wszystkie powiadomienia”: lista doczytywana porcjami przy przewijaniu, filtr
  „nieprzeczytane”, „oznacz wszystkie jako przeczytane”, akceptacja zamian jak w dzwonku.
- R3.4 API listy powiadomień jest stronicowane (nie wczytuje wszystkiego naraz).

## R4. Taryfy i okresy

- R4.1 Nowa wersja taryfy od wybranej daty startuje z cenami i ustawieniami wybranej wersji
  (wszystkie składniki), więc zmienia się tylko to, co się zmieniło; poprzednia wersja zamyka się
  sama (jak dziś).
- R4.2 Pozycje okresów w szkicu przechodzą same na taryfę ważną w ich dacie, gdy nowa wersja ją
  zastąpi (dziś zostają na starej z ostrzeżeniem `tariff_not_valid`).
- R4.3 Nowy okres może od razu dostać pozycje wszystkich aktywnych mediów (taryfa według daty,
  podpowiedź stanów „przed” jak dziś); medium bez ważnej taryfy jest pominięte i wymienione.
- R4.4 Miękkie ostrzeżenie, gdy medium z licznikiem nie ma odczytu ani ilości; publikacja z takim
  ostrzeżeniem pyta o potwierdzenie, ale nie blokuje.

## R5. Jakość

- R5.1 Testy nowych zachowań (backend przez HTTP, vitest dla widoków i komponentów), 9 testów
  specyfikacji i E2E Grudnia 2026 zielone.
- R5.2 Pełna bramka na PostgreSQL, review `flatflow-review`, podsumowanie etapu.
