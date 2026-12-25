# Etap 15 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Kod logowania | `apps/accounts/services.py` (`send_link`, `consume_code`), migracja `accounts/0011`, `POST /api/auth/verify-code/` | strona losuje sekret (`challenge`) i wysyła go z prośbą o link; mail niesie link i kod |
| Czekanie na mail | `components/SentMail.vue`, `lib/pending-login.ts` | pole na kod przy logowaniu i rejestracji; po powrocie do okna strona sprawdza, czy link już nie zalogował |
| Instalacja | `lib/install.ts`, `components/InstallPanel.vue`, `views/InstallView.vue` (`/install`), `site.webmanifest` | przycisk (zdarzenie `beforeinstallprompt`) i instrukcje dla Androida, iPhone'a i komputera |
| Stopka | `components/AppCredits.vue`, `public/base.html` | Mikrus i autor |

## Co sprawdzono (25.12.2026)

- Chrome i Edge 159 na komputerze zgłaszają `beforeinstallprompt` bez service workera (pomiar na
  własnym serwerze testowym). Według źródeł Chromium tak samo jest na Androidzie; na telefonie nie
  sprawdzono.
- iPhone: strona nie może sama otworzyć instalacji. Aplikacja z ekranu telefonu ma osobne ciasteczka;
  Safari od 17.2 kopiuje je tylko raz, w chwili dodania. Link z maila zawsze otwiera Safari.
- Android oraz Chrome i Edge na komputerze: aplikacja ma wspólne ciasteczka z przeglądarką, z której ją
  zainstalowano. Gdy link otworzy ta sama przeglądarka, aplikacja też jest zalogowana.
- Google Play (Pomoc Konsoli Play): konto 25 USD jednorazowo, dokument tożsamości, telefon z Androidem,
  a dla kont osobistych założonych po 13.11.2023 zamknięty test: co najmniej 12 osób przez 14 dni bez
  przerwy. W sklepie widać imię i nazwisko z dokumentu, kraj i e-mail; pełny adres przy zarabianiu. Aplikacja byłaby
  opakowaniem strony (Trusted Web Activity) z plikiem `/.well-known/assetlinks.json`.

## Decyzje i założenia

Status: **U** uzgodnione z userem, **P** propozycja do potwierdzenia.

| ID | Decyzja | Status |
|---|---|---|
| F1 | Kod w tym samym mailu co link (logowanie, rejestracja, zaproszenie wznowione ze strony logowania). Link działa jak dotąd | P |
| F2 | Kod ma 8 cyfr i 5 prób. Trafienie na ślepo wymaga średnio 20 milionów maili z naszego serwera, więc wystarcza istniejący limit 3 maili na 10 minut na adres, bez osobnej blokady konta (napastnik mógłby nią zamknąć komuś logowanie) | P |
| F3 | Kod jest związany ze stroną, która o niego poprosiła (ASVS 5.0, 6.6.2): przeglądarka losuje `challenge`, w bazie są tylko skróty SHA-256: sekretu i kodu razem z sekretem. Ktoś obcy nie zużyje cudzych prób, a z kopii bazy nie da się odczytać kodu | P |
| F4 | Jeden błąd `invalid_code` na każdą odmowę (zły, zużyty, wygasły, brak konta), żeby nie zdradzać kont. Wyjątki widzi tylko ktoś z dobrym kodem: `access_revoked` i `invalid_token`, gdy właściciel w tej samej chwili zmienił adres zaproszonej osoby | P |
| F5 | Prośba o kod (adres i sekret) zostaje w pamięci przeglądarki 15 minut, bo telefon potrafi zamknąć aplikację, gdy ktoś czyta maila. Znika po zalogowaniu, a po 15 minutach przy najbliższym otwarciu aplikacji. „Wyślij ponownie” nie kasuje poprzedniej prośby, dopóki nowy mail nie wyjdzie (limit 3 na 10 minut) | P |
| F6 | Bez service workera i trybu offline: do instalacji nie są potrzebne, a stara wersja strony w pamięci telefonu to częste źródło błędów | P |
| F7 | Zainstalowana aplikacja otwiera `/login`: gość widzi logowanie zamiast strony reklamowej, a zalogowana osoba od razu swoje mieszkanie. `id` manifestu to `/`, więc wcześniejsze instalacje się zaktualizują | P |
| F8 | Google Play na razie nie: koszt i 12 testerów nic nie dodają do instalacji ze strony. Kod niczego nie blokuje, więc można do tego wrócić | P |
| F9 | Stopka: „Powered by Mikrus” w obu językach (link do mikr.us, bez logo: serwis nie publikuje zasad jego użycia) i autor z imienia i nazwiska | U |
| F10 | Osoba z zaproszeniem najpierw otwiera link z niego, dopiero potem loguje się kodem: strona logowania nie wysyła zaproszenia drugi raz, dopóki poprzednie działa (treść wpisuje właściciel, więc byłaby to droga na spam). Mówi o tym zdanie pod polem na kod, takie samo dla każdego | P |
| F11 | Pasek górny na telefonie: język to krótki przycisk „PL” z listą, zawsze widać imię, a nazwa mieszkania jest mniejsza i ma do dwóch wierszy. Od 768 px zostaje przełącznik PL / EN | U |
| F12 | Lewy domek logo ma własny token `mark`: w ciemnym motywie śliwkowy `#b0507f` zamiast jasnoróżowego (okno miało kontrast 1,0:1, teraz 3,5:1). Przy motywie z koloru użytkownika liczy go `theme.ts`. Ikony aplikacji i karty przeglądarki bez zmian: biały domek lepiej widać w małym rozmiarze | U |
| F13 | „Więcej”: na górze pozostałe działy, takie same jak w dolnym pasku, pod linią reszta opcji z ikonami z paska bocznego | U |
