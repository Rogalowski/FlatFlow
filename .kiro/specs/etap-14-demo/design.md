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
| E11 | Rejestracja zostaje publiczna (`ALLOW_PUBLIC_SIGNUP=True` na serwerze) | U |
| E12 | Osoba dodana e-mailem jest rekordem bez konta (`User.invited_email`): właściciel widzi i poprawia to, co sam wpisał. Otwarcie linku z zaproszenia zakłada konto albo łączy z istniejącym (pobyty, dyżury, zakupy, dziennik). Kto był już w mieszkaniu tego właściciela, dołącza od razu. Wygasłe zaproszenie przychodzi ponownie po wpisaniu adresu na stronie logowania, jeśli adres nie ma konta; kto ma konto, prosi właściciela o nowe | P |
| E13 | 20 zaproszeń na dobę na właściciela; konto bez pierwszego logowania znika po 6 miesiącach (user 23.12.2026; wcześniej 7 dni) | P / U |
| E14 | Przy publicznej rejestracji były lokator z odciętym dostępem loguje się i może założyć własne mieszkanie; dawne odpowiada 403 i znika z list. Zaproszenie osoby usuniętej przed dołączeniem nadal nie działa. Bez publicznej rejestracji obowiązuje Test 5 (blokada linku) | U |
| E15 | Polityka prywatności: operator Jacek Rogowski (Szczecin), poczta OVH, bez Cloudflare (domena wskazuje wprost na mikr.us); Telegram i CallMeBot poza EOG za wyraźną zgodą, o której mówi panel kanałów; logi do 12 miesięcy (`MaxRetentionSec` w journald) | U |
| E16 | Odcięcie zamyka też boczne drogi (`cut_off`, `/review-ff` zadania 81): wszystkie zakończone pobyty tej osoby w mieszkaniu, czekającą propozycję przekazania, imiona przy kolorach, powiadomienia o zakupach, serwisie i sprzątaniu, prośby o zamianę. Wiadomości o własnym rachunku i wpłatach nadal wychodzą (H2 Etapu 10) | P |
| E17 | Zakończony pobyt nie wznawia zaproszenia ze strony logowania; konto, na które nikt się nie zalogował, bierze imię i język z zaproszenia | P |
| E18 | Strażnik logów `watch_log` (user 23.12.2026, po nagraniu o ataku agenta AI): co 10 min czyta z journald ostatnią godzinę i pisze do superusera przy błędzie serwera, nieudanym zadaniu, limicie całego serwera albo od 40 podejrzanych zdarzeń, najwyżej raz na godzinę; codzienny raport o 08:05 jako sygnał życia. W mailu same liczby, adresy IP zostają w logu. Gdy baza nie działa, mail idzie na `CONTACT_EMAIL`. Odmowy API (403 / 404) trafiają do logu jako `Security: refused` z trasą, bez treści od gościa | U / P |
| E19 | Najwyżej 20 prób rejestracji na 10 minut na całym serwerze (`SIGNUPS_PER_WINDOW`): limit na IP da się ominąć przez otwarty port. Liczą się próby, nie konta, inaczej limit zdradzałby, czy adres ma konto. Adres z `X-Forwarded-For` musi być poprawnym IP. Demo ma swój limit (50 kopii) | P |
| E20 | Ścieżki ukryte i z rozszerzeniem (`/.env`, `/.git/config`, `/x/y.php`) dają 404 zamiast strony aplikacji | P |
| E21 | Bez WAF na razie: przy otwartym porcie 20264 da się go ominąć. Droga: tunel Cloudflare, gunicorn tylko lokalnie, potem reguły (README, „Port 20264 i zapora aplikacji”). Bez automatycznej blokady IP (wspólne adresy sieci komórkowych) i listy jednorazowych skrzynek | P |
| E22 | Po webinarze o ARTEX (user 24.12.2026: wdrożyć to, co rekomendowane): limit wszystkich zapytań, 300 punktów na minutę na adres (IPv6 /64), odpowiedź 4xx = 10 punktów (poza 401), każde pełne 0,1 s procesora = 3, potem 429 do końca minuty (`RequestRateMiddleware`, S21). Bez dłuższej blokady (E21). Licznik w pamięci wspólnej procesów, bez Redisa i bez zapisu do bazy | U / P |
| E23 | Limity konta: 50 mieszkań i 2000 wpisów statystyk na dobę (S23). Zmienia H0 Etapu 10 („bez limitów”), które zapadło w trybie prywatnym | P |
| E24 | `watch_log` szuka też śladów włamania: pliki zmienione po deployu (`.deploy-runtime` to znacznik jego końca; kluczy SSH i plików logowania deploy nie rusza, więc dla nich liczy się sam czas), wpisy w crontabie, próba uruchomienia programu przez proces strony (odmowa w `config/wsgi.py`). Osobny temat maila „możliwe włamanie”. Własna zmiana (np. `.env`) też daje jeden mail (S22) | P |
| E25 | Raport dzienny pokazuje wolne miejsce na dysku i paczki ze znaną luką; osv.dev dostaje tylko nazwy i wersje paczek (S24). Luka bez wydanej poprawki jest informacją, nie alarmem, i nie blokuje `audit.sh` (przypadek `pillow` 13.0.0, S26; user 24.12.2026: deploy bez dodatkowych zmiennych), chyba że to wydanie podłożone przez napastnika (`MAL-…`) | U / P |
| E26 | Port 20264: najpierw zapora w systemie (prostsza, bez pośrednika widzącego ruch), tunel Cloudflare dopiero gdy będzie potrzebny WAF (README) | P |
| E27 | Okładka (pomiar po `/review-ff`: WebP na 70 kB zajmował 850 MB pamięci): PNG i WebP do 12,5 Mpx, JPEG dalej do 40, czytany w mniejszej skali; obrót dopiero po zmniejszeniu (S27). Zmienia B4 Etapu 9 | P |
