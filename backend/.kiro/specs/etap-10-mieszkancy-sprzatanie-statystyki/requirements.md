# Etap 10 — mieszkańcy, sprzątanie, statystyki użytkowania: wymagania

Źródło: wiadomość usera z 22.12.2026 (odpowiedzi na pytania Q z końca Etapów 6–9 i nowe pozycje
planu). Tryb pracy jak w Etapach 6–9: bez pytań w trakcie („Nie pytaj mnie”), decyzje P w
`design.md`, pytania zebrane na koniec. Część wizualna (modernizacja UI, krajobrazy, strona
główna „portfolio”) to Etap 11.

## 0. Odpowiedzi na pytania Q

- 0.1 MFA niepotrzebne (S11). Limitów nie ustawiać (S13 i nowe akcje). Właściciel może usunąć
  osobę z mieszkania (S9 → akcja 2.3). Pozostałe pytania: według rekomendacji agenta.

## 1. Konto i bezpieczeństwo (według rekomendacji)

- 1.1 Usunięcie konta jest zablokowane, dopóki osoba ma niezapłacone albo częściowo zapłacone
  udziały w opublikowanych rozliczeniach (komunikat z nazwami mieszkań).
- 1.2 Ciasteczko sesji z prefiksem `__Host-` na serwerze (HTTPS); polityka prywatności podaje
  aktualne nazwy ciasteczek.

## 2. Mieszkańcy

- 2.1 W panelu mieszkańców właściciel widzi: aktualnie mieszkających, zaplanowanych i historię
  (kto mieszkał, od kiedy do kiedy, zarchiwizowani), z pełnymi danymi (imię, nazwisko, telefon,
  e-mail), także gdy osoba mieszka teraz gdzie indziej.
- 2.2 Osoba z usuniętym kontem jest pokazana anonimowo (imię z dopiskiem „usunięty użytkownik”,
  bez danych kontaktowych); jej rozliczenia zostają.
- 2.3 Właściciel usuwa osobę z mieszkania jedną akcją: koniec pobytu (domyślnie dziś) i odcięcie
  dostępu; historia i rozliczenia zostają. Osoba znika z przyszłych dyżurów sprzątania.

## 3. Sprzątanie

- 3.1 Mieszkaniec sam rezerwuje dyżur (dzień albo cały tydzień): rezerwacja ustawia się od razu,
  pozostali (z właścicielem) dostają powiadomienie. Może odwołać własną rezerwację.
- 3.2 Zamiana: mieszkaniec wysyła prośbę do wskazanej osoby; zamiana ustawia się w grafiku od
  razu, a potwierdzenie czeka u adresata. Odrzucenie (albo wycofanie przez proszącego) przywraca
  poprzedni stan.
- 3.3 Właściciel może nadpisać przypisanie bez pytania kogokolwiek albo wysłać prośbę o
  przejęcie dyżuru z potrzebą akceptacji i polem „uwaga” (wyjaśnienie dla adresata).
- 3.4 Powiadomienia (In-App + e-mail do adresata, In-App do pozostałych) w języku odbiorcy.

## 4. Statystyki użytkowania (superuser)

- 4.1 Aplikacja zapisuje odsłony ekranów i kliknięcia elementów interfejsu zalogowanych osób,
  bez treści wpisów.
- 4.2 Osobna zakładka „Statystyki” widoczna tylko dla superusera systemu: aktywni użytkownicy,
  najczęstsze ekrany i akcje, aktywność dzienna, lista użytkowników z ostatnią aktywnością.
- 4.3 Polityka prywatności opisuje statystyki (cel, okres, kto widzi).

## 5. Jakość

- 5.1 Testy backendu (zamiany z cofnięciem, rezerwacje, prośba właściciela, usunięcie z
  mieszkania, przeszkoda usunięcia konta, statystyki i uprawnienia), vitest, E2E bez naruszeń CSP.
- 5.2 Pełna bramka na PostgreSQL, review, podsumowanie.
