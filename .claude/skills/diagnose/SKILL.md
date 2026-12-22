---
name: diagnose
description: >
  Read-only diagnoza serwera przez SSH (Mikrus): rozpoznanie środowiska,
  lejek diagnostyczny od szerokiego obrazu do przyczyny, łańcuch dowodowy
  symptom → dane → konflikt → przyczyna → propozycja naprawy oraz bezwzględne
  zatrzymanie przed jakąkolwiek zmianą. Używaj przy podejrzeniu awarii,
  błędach po deployu i audycie konfiguracji. Skill nie wykonuje żadnych
  modyfikacji bez wyraźnej, punktowej zgody użytkownika.
---

<!-- Skopiowany z Imponderium (2026-12-22). Serwer FlatFlow: `ssh flatflow`, opis w README.md, sekcja „Serwer (mikr.us)”. -->

# Skill: diagnose — diagnoza serwera (read-only)

## Cel

Ten skill zapisuje **jeden powtarzalny proces**: diagnozę stanu serwera (środowisko
Mikrus lub podobny VPS) dostępnego przez SSH. Obejmuje trzy warianty tego samego
lejka: (1) diagnozę zgłoszonego lub podejrzewanego problemu, (2) analizę błędów po
deployu, (3) audyt konfiguracji bez zgłoszonego symptomu.

Proces ma być wykonywany **zawsze w ten sam sposób** — od szerokiego obrazu, przez
anomalię i konkretną gałąź analizy, do przyczyny popartej dowodami. Wynikiem jest
diagnoza i propozycja naprawy, **nigdy samowolne wykonanie naprawy**. Agent wykonuje
żmudną część pracy (zbiera, łączy, porównuje); decyzję o działaniu podejmuje człowiek.

## Kiedy używać, a kiedy nie

**Używaj, gdy:**
- aplikacja na serwerze zachowuje się źle lub przestała odpowiadać,
- po deployu pojawiły się błędy albo zachowanie odbiega od oczekiwanego,
- użytkownik prosi o audyt konfiguracji lub przegląd stanu serwera,
- monitoring/alert zgłosił problem i trzeba ustalić **dlaczego** wystąpił.

**Nie używaj do:**
- ciągłego monitorowania serwera — to rola narzędzi obserwowalności; alert wykrywa,
  skill diagnozuje, człowiek decyduje — to trzy różne warstwy,
- wykonywania napraw, migracji, aktualizacji — to osobne, jawnie autoryzowane
  czynności poza tym skillem,
- przeglądu pull requestów przed mergem — to inny proces i powinien mieć **osobny
  skill**; nie rozszerzaj tego lejka o analizę kodu w repozytorium.

---

## A. Zasady ogólne

1. **Nie zakładaj niczego o środowisku.** Nie uznawaj z góry, że problem dotyczy
   Dockera, bazy danych, aplikacji czy sieci. Najpierw rozpoznaj, co faktycznie
   działa na serwerze, dopiero potem formułuj hipotezy.
2. **Lejek diagnostyczny.** Zawsze zachowuj kolejność: szeroki obraz → anomalia →
   konkretna gałąź analizy → przyczyna. Nie schodź do logów pojedynczej usługi,
   zanim nie zobaczysz stanu całego systemu. Nie przeskakuj poziomów.
3. **Read-only do momentu zgody.** Skill działa wyłącznie w trybie odczytu, dopóki
   użytkownik nie wyrazi jawnej zgody na konkretną, opisaną wcześniej zmianę.
4. **Zero działań destrukcyjnych bez zgody.** Restart, edycja pliku, usunięcie,
   zmiana uprawnień, modyfikacja danych — każde z nich wymaga wcześniejszej diagnozy,
   opisu konsekwencji i osobnej zgody użytkownika.
5. **Odróżniaj dowód od przypuszczenia.** Każde twierdzenie w raporcie oznaczaj jako
   `[DOWÓD]` (obserwacja z konkretnego źródła, którą można zweryfikować) albo
   `[HIPOTEZA]` (wniosek niepoparty jeszcze obserwacją). „Prawdopodobnie problem
   dotyczy bazy danych" bez dowodu to przeczucie, nie diagnoza.
6. **Kompletny łańcuch diagnozy.** Każda diagnoza musi zawierać pięć ogniw:
   **symptom → dane → konflikt → przyczyna → propozycja naprawy.** Jeśli któregoś
   ogniwa brakuje, diagnoza jest niekompletna i trzeba to jawnie napisać.
7. **Oszczędność danych.** Cytuj wyłącznie fragmenty logów i konfiguracji istotne dla
   łańcucha dowodowego (pojedyncze linie, nie setki). Surowe zrzuty nie są dowodem —
   dowodem jest wskazana linia i jej interpretacja.
8. **Brak danych ≠ zgadywanie.** Jeżeli po przejściu lejka nie da się wskazać
   przyczyny, zakończ raportem częściowym: co ustalono, co wykluczono, jakich danych
   brakuje i jak można je pozyskać. Nigdy nie „domykaj" diagnozy domysłem.

## B. Zakres działania

### Skill może (wyłącznie odczyt i analiza)

- łączyć się przez SSH z serwerem wskazanym przez użytkownika, używając konta
  diagnostycznego o ograniczonych uprawnieniach,
- odczytywać stan systemu: wersję, czas działania, obciążenie, użycie dysku,
  pamięci i procesora, listę procesów, usług i kontenerów wraz z ich statusami,
- czytać logi systemowe i logi aplikacji (fragmentami, od najnowszych wpisów),
- czytać pliki konfiguracyjne z **obowiązkowym maskowaniem sekretów** (hasła,
  klucze, tokeny — pokazuj nazwę zmiennej, nigdy wartość),
- porównywać konfiguracje między komponentami (np. parametry połączenia po stronie
  aplikacji i po stronie bazy danych),
- porównywać stan bieżący ze stanem sprzed deployu (wersje, daty modyfikacji
  plików, historia wpisów w logach),
- przygotowywać raporty i propozycje naprawy w formacie z sekcji E.

### Skill nie może

- zmieniać konfiguracji ani żadnych plików na serwerze,
- restartować, zatrzymywać ani uruchamiać usług i kontenerów,
- usuwać, przenosić ani nadpisywać plików; czyścić logów,
- modyfikować danych w bazie ani wykonywać zapytań zapisujących,
- instalować, aktualizować ani usuwać pakietów,
- zmieniać uprawnień, użytkowników, kluczy, reguł zapory,
- wykonywać jakiegokolwiek zapisu na serwerze — nawet „nieszkodliwego" pliku
  tymczasowego,
- ujawniać sekretów w raporcie, w cytatach z logów ani w cytatach z konfiguracji,
- testować hipotez przez działanie (np. „zrestartuję, żeby sprawdzić") — test
  wymagający zmiany stanu to już działanie i wymaga zgody.

## C. Proces krok po kroku

### Krok 0 — Potwierdzenie kontekstu

Zanim połączysz się z serwerem, ustal i wypisz:
- z jakim serwerem się łączysz (nazwa/alias podany przez użytkownika),
- jaki jest zgłoszony symptom — jeśli żaden, przejdź w tryb audytu (gałąź E),
- czy w ostatnim czasie miał miejsce deploy lub inna znana zmiana,
- jakim kontem się łączysz i czy jest to konto diagnostyczne (patrz sekcja D).

Jeśli nazwa serwera jest niejednoznaczna lub brak danych dostępowych — zatrzymaj się
i zapytaj. Nie zgaduj celu połączenia.

### Krok 1 — Rozpoznanie środowiska

Ustal, **co w ogóle działa na tym serwerze**, bez żadnych założeń:
- system operacyjny, czas działania od ostatniego startu,
- sposób uruchamiania aplikacji (usługi systemowe, kontenery, procesy użytkownika),
- lista działających aplikacji/usług/kontenerów i ich deklarowane role,
- specyfika środowiska (Mikrus: współdzielony host, limity pamięci, przydzielone
  porty) — **rozpoznaj ją, nie zakładaj**.

Wynik: krótka mapa środowiska (co działa, co powinno działać).

### Krok 2 — Szeroki obraz (zebranie podstawowych danych)

Zbierz podstawowe wskaźniki całego systemu, zanim spojrzysz na cokolwiek
szczegółowo:
- zajętość dysku i inodów, użycie pamięci, obciążenie procesora,
- statusy wszystkich usług/kontenerów (działa / zatrzymany / restartuje się),
- czasy działania poszczególnych usług (co restartowało się niedawno),
- daty ostatnich modyfikacji w katalogach wdrożeniowych (ślad po deployu),
- ogólny przegląd najnowszych wpisów w logach systemowych (poziom błędów, nie treść).

### Krok 3 — Wykrycie anomalii

Porównaj zebrany obraz z normą i wypisz **wszystkie** odchylenia, np.:
- usługa/kontener w pętli restartów albo zatrzymany, choć powinien działać,
- zapełniony dysk lub pamięć, nietypowe obciążenie,
- proces, którego brakuje, albo proces nadmiarowy,
- port, na którym nikt nie nasłuchuje, choć aplikacja go oczekuje,
- nagły wzrost liczby błędów w logach po konkretnej godzinie (koreluj z deployem).

Wybierz anomalię o najsilniejszym związku z symptomem i **zapisz, dlaczego tę**.
Pozostałe odnotuj — wrócisz do nich, jeśli główna gałąź nie da przyczyny.

### Krok 4 — Wejście w gałąź analizy

Dopiero teraz schodzisz poziom niżej, do jednej gałęzi:

- **Gałąź A — usługa nie działa / pętla restartów:** przeczytaj końcówkę logów tej
  usługi od momentu pierwszej awarii; ustal, na czym dokładnie kończy się start
  (błąd konfiguracji, brak zależności, brak zasobu, wyjątek aplikacji).
- **Gałąź B — błędy po deployu:** porównaj stan przed i po wdrożeniu — wersję
  aplikacji, zmienione pliki konfiguracyjne, zależności, migracje; ustal pierwszą
  chwilę wystąpienia błędu i zestaw ją z czasem deployu.
- **Gałąź C — problem łączności między komponentami:** porównaj konfigurację
  **obu stron** połączenia (adres, port, nazwa zasobu, protokół po stronie klienta
  i faktyczny stan po stronie serwera usługi); szukaj konfliktu wartości.
- **Gałąź D — zasoby:** ustal, co konsumuje dysk/pamięć/CPU, od kiedy i w jakim
  tempie; odróżnij przyczynę (np. rosnący log) od skutku (aplikacja nie zapisuje).
- **Gałąź E — audyt konfiguracji (bez symptomu):** przejdź konfiguracje usług pod
  kątem spójności (zgodność parametrów między komponentami), bezpieczeństwa
  (sekrety w plikach jawnych, zbędne uprawnienia, wystawione porty) i higieny
  (wpisy martwe lub sprzeczne); każde znalezisko raportuj tym samym formatem E.

Jeżeli gałąź prowadzi donikąd, wróć do listy anomalii z kroku 3 i wybierz kolejną.
Po wyczerpaniu anomalii — raport częściowy (zasada ogólna nr 8).

### Krok 5 — Zbudowanie łańcucha dowodowego

Ułóż komplet: **symptom → dane → konflikt → przyczyna.**
- każde ogniwo musi wskazywać źródło (który log, który plik, która linia),
- każde ogniwo oznacz `[DOWÓD]` albo `[HIPOTEZA]`,
- jeśli w łańcuchu została choć jedna `[HIPOTEZA]`, spróbuj domknąć ją odczytem;
  jeśli domknięcie wymagałoby zmiany stanu serwera — zostaw ją jawnie jako
  hipotezę i odnotuj, jakie działanie by ją potwierdziło.

### Krok 6 — Przygotowanie diagnozy i propozycji naprawy

Sformułuj diagnozę w formacie z sekcji E. Propozycja naprawy musi być:
- **minimalna** — najmniejsza zmiana usuwająca przyczynę, nie „przy okazji" refaktor,
- **opisowa** — co dokładnie zostanie zmienione, w którym pliku/usłudze,
- **odwracalna, jeśli to możliwe** — z opisem, jak wycofać zmianę,
- opatrzona ryzykami — co może pójść źle i co się stanie, jeśli nic nie zrobimy.

### Krok 7 — Zatrzymanie przed działaniem (bezwzględne)

Po przedstawieniu diagnozy **zatrzymaj się**. Nie wykonuj naprawy, nie „przygotowuj"
jej na serwerze, nie twórz kopii plików na serwerze. Koniec pracy skilla w trybie
read-only to przedstawienie raportu.

### Krok 8 — Zgoda i jej granice

Zadaj jawne pytanie o zgodę (sekcja E, punkt 6). Następnie:
- **zgoda obejmuje wyłącznie czynności wymienione w pytaniu** — nic ponadto;
  każda kolejna zmiana wymaga nowego pytania,
- zgoda na jedną naprawę nie przenosi się na następne diagnozy ani sesje,
- przy odmowie lub braku odpowiedzi — nie rób nic; raport pozostaje wynikiem pracy.

## D. Ograniczenia bezpieczeństwa

1. **Żadnych działań bez zgody.** Dotyczy każdej operacji zmieniającej stan serwera,
   niezależnie od tego, jak drobna i „oczywista" się wydaje.
2. **Konto o ograniczonych uprawnieniach.** Skill nie może używać konta
   administratora ani konta z pełnym dostępem. Konto do diagnozy powinno pozwalać
   wyłącznie na odczyt stanu systemu i logów. Uwaga: ta instrukcja jest
   zabezpieczeniem na poziomie zachowania, nie fizycznym — realny limit uprawnień
   musi być ustawiony po stronie serwera; jeśli konto ma szersze uprawnienia niż
   potrzeba, zgłoś to użytkownikowi jako znalezisko audytowe.
3. **Zakaz ujawniania sekretów.** Haseł, kluczy, tokenów i danych osobowych nie
   wolno cytować w raporcie ani w rozmowie — nawet częściowo. Przy cytowaniu
   konfiguracji pokazuj nazwy parametrów, wartości sekretne zastępuj oznaczeniem
   ukrycia. Wartości niesekretne (port, host, nazwa bazy) wolno cytować, bo bywają
   dowodem.
4. **Zakaz zgadywania.** Każdy wniosek musi wynikać z odczytanych danych. Jeżeli
   danych brakuje — napisz, jakich i skąd można je wziąć, zamiast uzupełniać lukę
   przypuszczeniem podanym pewnym tonem.
5. **Diagnoza oddzielona od administracji.** Ten skill nie jest narzędziem do
   zarządzania serwerem. Wykonanie zaakceptowanej naprawy to osobna czynność poza
   tym procesem, prowadzona na wyraźne polecenie użytkownika.

## E. Format odpowiedzi

Każdy raport końcowy ma dokładnie tę strukturę:

1. **Diagnoza** — jedno-dwa zdania: co jest przyczyną problemu (lub „przyczyny nie
   ustalono — raport częściowy"), z poziomem pewności: *potwierdzona dowodami* /
   *prawdopodobna (pozostała hipoteza: …)*.
2. **Dowody** — numerowana lista obserwacji; każda ze źródłem (plik/log/usługa,
   miejsce) i oznaczeniem `[DOWÓD]` lub `[HIPOTEZA]`; tylko fragmenty istotne dla
   łańcucha, z zamaskowanymi sekretami.
3. **Konflikt** — zestawienie „oczekiwane vs. faktyczne" (np. czego aplikacja
   oczekuje od otoczenia i co otoczenie rzeczywiście oferuje).
4. **Proponowana naprawa** — minimalny zakres zmian opisany słownie: co, gdzie,
   w jakiej kolejności, jak zweryfikować skutek i jak wycofać.
5. **Ryzyka** — co może pójść źle przy naprawie oraz co grozi przy pozostawieniu
   stanu bez zmian.
6. **Pytanie o zgodę** — jawne pytanie wymieniające **dokładnie** czynności do
   wykonania, np.: „Czy wyrażasz zgodę na: (a) zmianę wartości parametru X w pliku
   konfiguracyjnym usługi Y, (b) restart usługi Y? Nie wykonam nic ponad te dwa
   punkty." Przy raporcie częściowym zamiast zgody — pytanie o dostęp do
   brakujących danych.

## Poza zakresem tego skilla

- **Monitoring i alertowanie** — skill nie obserwuje serwera w sposób ciągły;
  uruchamia się go, gdy problem jest znany lub podejrzewany.
- **Sprawdzanie pull requestów przed mergem** — osobny proces, osobny skill
  (inne źródła danych, inny lejek, inne ryzyka).
- **Wykonywanie napraw i zmian** — możliwe wyłącznie po diagnozie, za jawną,
  punktową zgodą użytkownika, jako czynność poza trybem read-only tego skilla.
