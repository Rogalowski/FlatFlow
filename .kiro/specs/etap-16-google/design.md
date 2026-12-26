# Etap 16 — projekt i decyzje

## Przebieg

1. „Kontynuuj z Google” (`components/GoogleButton.vue`) → `POST /api/auth/google/start/`: backend losuje
   `state`, `nonce` i sekret PKCE, zapisuje je w podpisanym ciasteczku na 10 minut i oddaje adres Google.
2. Google odsyła na `/auth/google?code=…&state=…` (`views/GoogleView.vue`), a strona wysyła oba do
   `POST /api/auth/google/`.
3. Backend (`apps/accounts/google.py`) sprawdza `state` z ciasteczkiem, wymienia kod na token (połączenie
   serwera z Google) i sprawdza `iss`, `aud`, `exp`, `nonce` oraz to, czy Google ręczy za adres.
4. Jest konto: sesja. Nie ma: podpisany bilet na 15 minut, formularz z imieniem i
   `POST /api/auth/google/signup/`.

## Co sprawdzono (25.12.2026, dokumentacja Google i Meta)

- Zakres `openid email` nie wymaga weryfikacji aplikacji, a nawet w trybie testowym wpuszcza każdego. Weryfikacja marki (nazwa i logo na ekranie
  Google) jest opcjonalna.
- Token odebrany wprost od Google po HTTPS, z sekretem klienta, nie wymaga sprawdzania podpisu.
- Google ręczy za adres tylko przy `@gmail.com` oraz przy koncie firmowym (`email_verified` i `hd`). Przy
  innych adresach (np. `@wp.pl`) zaleca dodatkowe potwierdzenie.
- Turnstile: plan darmowy wystarcza (20 widżetów, bez limitu sprawdzeń), domena nie musi być w Cloudflare.
  Token działa raz i 5 minut. Zły sekret przychodzi jako HTTP 400 z kodem `invalid-input-secret` (sprawdzone
  kluczami testowymi Cloudflare, razem z prawdziwym skryptem na stronie rejestracji).
- Umami: API `https://gateway.umami.is/api/send` przyjmuje wizytę bez ich skryptu (sprawdzone jedną prawdziwą
  wizytą: odpowiedź miała `sessionId`). Adresu IP nie zapisuje w statystykach, ale może go mieć w dziennikach; plan darmowy trzyma dane 6 miesięcy.
- Produkcja, 25.12.2026: serwer wysyła do Google dobry adres powrotu, a Google odpowiada `redirect_uri_mismatch`, bo
  nie ma go na liście klienta OAuth. Turnstile z prawdziwym
  kluczem pokazuje się bez błędu domeny; całej rejestracji nie sprawdzono (automat dostał pole do kliknięcia).
- Facebook: weryfikacja firmy jest warunkiem Advanced Access, czyli logowania osób spoza zespołu
  aplikacji; pole `email` bywa puste, a dokumentacja nie mówi, że jest potwierdzone.

## Decyzje i założenia

Status: **U** uzgodnione z userem, **P** propozycja do potwierdzenia.

| ID | Decyzja | Status |
|---|---|---|
| G1 | Tylko Google. Facebook odkładamy: wymaga weryfikacji firmy i nie gwarantuje potwierdzonego adresu, a u nas konto to adres | U |
| G2 | Bez nowej biblioteki: dwa wywołania HTTPS przez `urllib`, tak jak Telegram | U |
| G3 | Wejście przez Google znaczy tyle, co otwarcie linku z maila: dowód, że adres jest Twój. Nie zapisujemy identyfikatora Google, więc nie ma migracji, łączenia ani odłączania kont; ta sama osoba może raz wejść przez Google, a raz linkiem | U |
| G4 | Loguje tylko adres, za który Google ręczy (`@gmail.com` albo konto firmowe). Inaczej ktoś z dawnym dostępem do skrzynki mógłby wejść na konto jej nowego właściciela | U |
| G5 | Brak konta: najpierw pytanie o imię. Konto nie powstaje po cichu, bo `jan.kowalski@gmail.com` i `jankowalski@gmail.com` to jedna skrzynka, a u nas dwa adresy, i ktoś szukałby swoich mieszkań na pustym koncie | U |
| G6 | Zaproszenie do mieszkania nadal przyjmuje się tylko linkiem z zaproszenia (`joining.py`); strona o tym mówi | U |
| G7 | Stan logowania w podpisanym ciasteczku, nie w sesji: samo kliknięcie nie zakłada wiersza w bazie. Na serwerze ma prefiks `__Host-`, jak ciasteczko sesji | U |
| G8 | Jeden komunikat na każdą nieudaną próbę (`google_failed`), a powód tylko w logu, bez adresu. `watch_log` liczy je razem ze złymi linkami | U |
| G9 | Przycisk pod formularzem z adresem, po „albo”: działa tylko dla części osób, a link dla wszystkich. Kolory, odstępy i logo według zasad Google, font nasz (Figtree zamiast Google Sans) | U |
| G10 | Cloudflare Turnstile tylko w formularzu rejestracji (prośba usera). Bez niego ktoś z wieloma adresami IP zajmie limit 20 rejestracji na 10 minut i zamknie formularz wszystkim. Nie przy logowaniu: haseł nie ma, więc nie ma czego zgadywać, a maile ograniczają limity na adres i IP. Rejestracja przez Google go nie potrzebuje. Demo: gdy `watch_log` napisze, że zamknął je limit serwera | U |
| G11 | Gdy Cloudflare nie odpowiada albo sekret jest zły, rejestracja e-mailem odmawia (`captcha_failed`), a `watch_log` od razu o tym pisze. Przepuszczanie bez sprawdzenia dałoby botom to, na co czekają. Awaryjne wyłączenie: puste klucze i `./deploy.sh prod --restart`. Zły sekret wykrywa już smoke test | U |
| G12 | Skrypt Cloudflare wczytuje się dopiero, gdy ktoś zacznie wypełniać formularz, a pole do kliknięcia widać tylko wtedy, gdy Cloudflare ma wątpliwości. CSP: skrypt wpuszcza nasz nonce, dochodzi tylko `frame-src https://challenges.cloudflare.com` i tylko z kluczem w `.env`. Adresu IP gościa nie wysyłamy z serwera | P |
| G13 | Umami liczy odwiedziny stron otwartych bez logowania (prośba usera). Zamiast wklejonego skryptu mały własny kod przez ich API: obcy skrypt działałby z prawami zalogowanej osoby i sam zgłaszałby adresy z tokenami. Ekrany po zalogowaniu pokazują własne statystyki (Etap 10), więc do Umami nie idą, tak jak kroki logowania (`/auth/…`). Przeglądarki z „Nie śledź” nie liczymy (sprzeciw z RODO). Identyfikator strony jest domyślny w `settings.py`, bo i tak widać go w stronie | P |
| G14 | `www.` przekierowuje na adres z `SITE_URL` (301, też API i pliki). Linki w mailach, powiadomieniach i PDF powstają z `SITE_URL`, więc już były bez `www` | U |
| G15 | `/.well-known/ai-security-notice`: strona mówi agentom AI, że pentesty, testy obciążeniowe i skany są zabronione, na wzór pliku Mikrusa (prośba usera, 25.12.2026). Widok Django obok `robots.txt`, więc wchodzi z każdym deployem bez zmian w `deploy.sh`; bez wtyczki, bo standardu na to nie ma. Localhost jest wyłączony z zakazu: tam robimy własne próby. Bez własnego nagłówka: `X-AI-Agent-Info` dokleja już proxy Mikrusa | U / P (treść) |
| G16 | Zmiana danych do wpłat (konto, odbiorca, BLIK) wymaga kodu z maila właściciela (zgoda usera, 26.12.2026). Kod potwierdza dokładnie te dane, które pokazuje mail: skrót powstaje z nich, mieszkania, osoby i klucza serwera. Zasady jak przy kodzie do logowania: 8 cyfr, raz, 15 minut, 5 prób, 3 maile na 10 minut; nowy unieważnia poprzedni. Bez kodu nie zapisuje się nic z formularza. Numeru telefonu osoby nie potwierdzamy: mail nie dowodzi, czyj jest numer, a numer niczego nie otwiera | U |
| G17 | Bez kodu tylko pierwsze wpisanie danych, dopóki nikt poza właścicielem nie miał tu pobytu, bo nikt jeszcze nie płaci; mail o zmianie wychodzi i tak. Demo nie wysyła maili, więc zapisuje od razu. W panelu admina te pola są tylko do odczytu | P |
| G18 | Po zmianie `PAYEE_CHANGED` (kategoria „Media i wpłaty”, ważne): mieszkańcy i osoby po wyprowadzce z niezapłaconym rachunkiem, w treści tylko końcówki numerów, bo idzie też przez Telegram i WhatsApp. Do właściciela mail wychodzi nawet z wyłączoną kategorią: ktoś na jego koncie mógłby ją najpierw wyłączyć | U / P (zakres osób) |
| G19 | Ciemny motyw na stronach dla niezalogowanych (prośba usera, 26.12.2026): przełącznik w górnym pasku, ten sam wybór co w aplikacji (`localStorage`), domyślnie jasny. Ciemny jest też zrzut pulpitu. Na telefonie zamiast „English” jest „EN”, bo pasek się nie mieścił | U / P (szczegóły) |
| G20 | Propozycja przekazania mieszkania wymaga kodu z maila właściciela (zgoda usera, 26.12.2026): bez niego ktoś przy odblokowanym komputerze oddałby mieszkanie sobie i wpisał własne konto. Zasady i kod wspólne z G16 (`send_approval_code`, `use_approval_code`), kod pasuje tylko do adresu z maila. Limit 3 na 10 minut liczy prośby o kod. O przyjęciu dawny właściciel dostaje mail nawet z wyłączoną kategorią | U |
| G21 | Rok zakupów zamyka się dopiero po jego końcu (prośba usera, 26.12.2026; wcześniej od 1 grudnia, a późniejsze zakupy z grudnia przepadały). Od 1 stycznia 08:00 przypomnienie do osób z kolejki (też e-mail, kategoria „Zakupy”), 6 stycznia 08:00 zamyka timer przypomnień, a w dzienniku podpisuje się aplikacja. Tylko w styczniu: po dłuższej przerwie serwera nie zmienia kolejki, której ludzie już się trzymają. Pomija rodzinę, demo, wyłączony moduł, rok zamknięty ręcznie i mieszkanie z jedną osobą. Każdy rok raz, więc skasowane potem przeniesienie nie wraca. Roku przepisanego do aplikacji dopiero po 6 stycznia nie zamyka: pierwszy wpis przeszedłby sam, zanim ktoś dopisze resztę | U / P (szczegóły) |
