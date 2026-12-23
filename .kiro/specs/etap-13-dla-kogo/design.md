# Etap 13 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Rodzaj i części | `apps/apartments/models.py` | `ApartmentKind`, `Apartment.kind`, `Apartment.modules` (lista JSON), `Tenancy.manages` (lista części, które prowadzi ta osoba); migracje `apartments/0004` i `0005` |
| Uprawnienia | `apps/apartments/access.py` | `can_manage(część)`: właściciel albo trwający pobyt poza Wynajmem z tą częścią w `manages`; `require_manager(user, mieszkanie, część)` → 403 `manager_required`; `require_owner()` zostaje dla ustawień |
| Osoba bez konta | `apps/accounts/` | `User.has_account`, adres techniczny `@no-account.invalid`, `create_person()`, `give_account()`; migracja `accounts/0007` |
| Rodzina w mediach | `apps/utilities/services/` | sam koszt pozycji bez udziałów (`calculator.py`), `visible_periods()` w `billing.py` |
| Śmieci | `apps/waste/`, `frontend/src/views/waste/` | `WastePickup` (frakcja, nazwa, data), API, `remind()` w `send_reminders` |
| Reguły i plik `.ics` | `frontend/src/lib/waste.ts`, `lib/ics.ts` | daty „co N tygodni” i odczyt pliku w przeglądarce (`ical.js`, osobny plik ładowany przy imporcie) |
| Wpłata dobrowolna | `DONATE_URL` w settings | link w pasku bocznym, menu „Więcej” i na stronach publicznych |
| Pierwszy dzień tygodnia | `apps/apartments/models.py`, `apps/cleaning/services.py` | `Apartment.week_starts_on` (0 = poniedziałek), `set_week_start()` przesuwa cały grafik, `PUT /api/apartments/{id}/cleaning-week/`; migracja `apartments/0006` |
| Motyw i paleta | `frontend/src/styles/main.css`, `lib/theme.ts`, `lib/chart.ts` | tokeny nazwane rolą (`brand`, `accent`, `tint`, `ok`…), ciemny motyw w `:root[data-theme='dark']`, kolory wykresów |
| Pulpit | `apps/reports/dashboard.py`, `DashboardView.vue`, `DashboardTile.vue`, `TileArt.vue`, `CostBars.vue` | kolorowe kafle z rysunkami, lista niezapłaconych udziałów z „Dodaj wpłatę” (`PaymentForm.vue`) |
| Marka | `components/BrandMark.vue`, `backend/scripts/brand_images.py`, `apps/core/pdf.py` | Mieszko (E10 Etapu 14; wcześniej dwa domki), ikony i obraz podglądu linku, kolory PDF |

## Decyzje i założenia

Status: **U** uzgodnione, **P** propozycja zatwierdzona razem z planem.

| ID | Decyzja | Status |
|---|---|---|
| D1 | Rodzaj wybiera się przy tworzeniu mieszkania, nie przy rejestracji: jedna osoba może prowadzić dom i wynajmować kawalerkę | P |
| D2 | W Rodzinie i u Współlokatorów prowadzący zaznacza przy osobie, **które części** ma z nim prowadzić (Media, Zakupy, Sprzątanie, Serwis, Śmieci). W pozostałych może tyle, co każdy. W Wynajmie edytuje tylko właściciel | U |
| D3 | Współprowadzący nie zmienia ustawień. Te (osoby, numer konta, rodzaj, części) oraz usunięcie i przekazanie zostają przy prowadzącym, żeby nikt nie podmienił konta ani nie odciął innych | P |
| D4 | Rodzina: same koszty domu i wykresy, bez podziału na osoby, czynszu, terminów i wpłat | U (wpłaty) / P (podział) |
| D5 | W Rodzinie można dodać osobę samym imieniem (np. dziecko). Po dopisaniu e-maila dostaje zaproszenie i widzi wszystko na swoim telefonie | U |
| D6 | Nazwisko i telefon obowiązkowe tylko dla lokatora w Wynajmie; rejestracja: imię i e-mail (zmienia K7 z Etapu 7) | U |
| D7 | Bez QR, Google Pay i Apple Pay. Zostaje numer konta, odbiorca, tytuł i BLIK z „Kopiuj” (zmienia QR ZBP ze specyfikacji) | U |
| D8 | Śmieci: terminy ręcznie + plik `.ics` + informacja o EcoHarmonogramie (link, bez pobierania z ich API) | U |
| D9 | Media i ręczne taryfy bez zmian | U |
| D10 | Istniejące mieszkania: Wynajem i wszystkie części, więc nic się w nich nie zmienia | P |
| D11 | Pierwszy dzień tygodnia w grafiku sprzątania wybiera osoba, która prowadzi sprzątanie (domyślnie poniedziałek). Zmiana dotyczy całego mieszkania i przesuwa cały grafik | U |
| D12 | Nazwa dla użytkownika: **Mieszkownik** (zmienia Kwaternik z Etapu 12). Repo, baza i serwer dalej FlatFlow | U |
| D13 | Paleta z plansz usera (bakłażan, koral, żółty, róż, błękit), logo „dwa domki” i kolorowe kafle na pulpicie; menu i układ pozostałych stron zostają (zmienia zieloną paletę ze specyfikacji i „K” z Etapu 12) | U |
| D14 | Ciemny motyw włączany w nawigacji (zmienia „wyłącznie Light Mode” ze specyfikacji) | U |
| D15 | Wybór motywu pamięta urządzenie, nie konto: telefon może być ciemny, a komputer jasny. Domyślnie jasny | P |
| D16 | Ładniejszy i czytelniejszy font: Figtree zamiast Familjen Grotesk, podstawowy rozmiar 17 px | U (zmiana) / P (krój) |

| | Rodzina | Współlokatorzy | Wynajem |
|---|---|---|---|
| Kto prowadzi | prowadzący + współprowadzący | jak obok | właściciel |
| Media | koszt i wykresy | podział na osoby, wpłaty | jak dotąd |
| Czynsz | nie | opcjonalnie | opcjonalnie |
| Pokoje | ukryte (jeden „Dom”) | jeden na start, można dodać | jak dotąd |
| Zakupy | lista i sumy, bez kolejki | kolejka | kolejka |
| Sprzątanie, serwis, śmieci | tak | tak | tak |

Szczegóły ustalone przy pisaniu kodu:

- Zmiana na Rodzinę i wyłączenie Mediów: 409 `unpaid_shares`, gdy są niezapłacone udziały. Zmiana z
  Rodziny na inny rodzaj: 409 `people_without_account`, gdy mieszka tu osoba bez konta (dostałaby
  rachunki, których nikt nie zobaczy).
- Miesiące zatwierdzone jako Rodzina nie mają udziałów, więc po zmianie rodzaju widzą je tylko
  prowadzący i współprowadzący. Ponownie otwarty i opublikowany taki miesiąc to pierwszy rachunek, a nie
  korekta.
- Dopisany e-mail zmienia już tylko administrator (panel): gdyby mógł to zrobić prowadzący, mógłby
  przejąć konto osoby, która należy też do innego mieszkania.
- W bazie są gotowe daty odbiorów, nie reguła: odbiór przesunięty przez święto to zmiana jednego wpisu.
  Limity: 200 dat w żądaniu, 1000 przyszłych na mieszkanie, najwyżej dwa lata naprzód.
- Przypomnienie o śmieciach od 18:00 dnia poprzedniego dostają mieszkańcy z kontem, nie właściciel,
  który mieszka gdzie indziej.
- Zmiana pierwszego dnia tygodnia pyta o zgodę i przesuwa wszystkie tygodnie, też minione: tydzień to
  zawsze siedem dni od wybranego dnia, a zadania z konkretną datą zostają w swoim dniu. Inni dostają o tym
  powiadomienie w aplikacji, a plan przesuniętego tygodnia wychodzi drugi raz z nowymi datami, tylko do
  osób, które wtedy tu mieszkają. Przed cofnięciem migracji `apartments/0006` ustaw wszędzie poniedziałek:
  cofnięcie nie przesuwa grafiku.
- „Opłacone” i „zrobione” mają osobną zieleń (`ok`), bo różowy akcent czytałby się jako problem. Teksty
  i etykiety mają kontrast co najmniej 4,5:1 w obu motywach, też bursztynowe (dług z Etapu 12).
- Własny kolor osoby na zadaniach i znacznikach dostaje czarny albo biały tekst, zależnie od tego, który
  jest czytelniejszy (`textOn`).
- Pulpit dostaje najwyżej cztery niezapłacone udziały (`payments.open`) i ich liczbę; osoba, która nie
  prowadzi mediów, dostaje `null`.
- Kolory pojemników (`lib/waste.ts`) są danymi, a nie tokenami UI: powtarzają kolory ze wspólnego
  systemu segregacji. Obok koloru zawsze stoi nazwa.
- Plik `.ics` zostaje w przeglądarce; na serwer idą tylko wybrane daty i nazwy.
- Mieszkania z historią nadal nie da się usunąć. Dotyczy to też Rodziny z rachunkami, więc prowadzący
  usunie konto dopiero po przekazaniu mieszkania osobie z kontem.

## Dane do testowania (`seed_dev`)

- Seedy z arkusza bez zmian: zrzut bazy po `seed_2026` i `seed_history` z kodu sprzed Etapu 13 i z obecnego
  jest taki sam (989 wierszy; różni się tylko losowe hasło-zaślepka i godzina uruchomienia).
- `seed_dev` zakłada po jednym mieszkaniu każdego rodzaju, za każdym razem z inną rolą usera. Rozpoznaje je
  po adresie „Dane testowe (seed_dev)”; `--reset` i `--remove` usuwają tylko mieszkania z tym adresem.
- Działa wyłącznie przy `DEBUG=True`, bez wyjątku `--force`. Konta `@dev.invalid` zostają po usunięciu, bo
  ktoś mógł je dodać do innego mieszkania.
- `reset_seed` czyści całą bazę, więc usuwa też te mieszkania.

## Zmiana domeny (kroki usera)

Docelowo `https://mieszkownik.pl` i `https://www.mieszkownik.pl` (user 23.12.2026).
Subdomenę `mieszkownik.mikrus.dev` user usunął tego samego dnia.

1. DNS w OVH, dla `mieszkownik.pl` i `www`: rekord A na proxy mikr.us (`135.181.95.85`), bez rekordów A i
   AAAA serwera OVH. MX i SPF zostają: obsługują `kontakt@mieszkownik.pl`.
2. Panel mikr.us: obie nazwy na port 20264. Dalej dopiero, gdy obie otwierają się po HTTPS bez błędu
   certyfikatu: linki w mailach prowadzą pod `SITE_URL`.
3. `backend/.env` na serwerze:
   ```
   APP_NAME=Mieszkownik
   SITE_URL=https://mieszkownik.pl
   ALLOWED_HOSTS=mieszkownik.pl,www.mieszkownik.pl
   CSRF_TRUSTED_ORIGINS=https://mieszkownik.pl,https://www.mieszkownik.pl
   CONTACT_EMAIL=kontakt@mieszkownik.pl
   NUM_PROXIES=1
   ```
   Adres w `DEFAULT_FROM_EMAIL` bez zmian: pocztę wysyła serwer mikr.us, a SPF `mieszkownik.pl` wymienia
   tylko OVH. Lokalnie wystarczą `APP_NAME` i nadawca.
4. Deploy (README, „Serwer (mikr.us)”); smoke test ma pokazać `ok   public https (https://mieszkownik.pl)`.
5. Sprawdzenie `NUM_PROXIES` telefonem na nowym adresie (README, „Serwer”, krok 3): nowa domena omija
   Cloudflare. Próbna wiadomość z „Kontakt”: smoke test sprawdza tylko logowanie do SMTP.

`www` pokazuje tę samą aplikację; adres kanoniczny, mapa witryny i linki w mailach są zawsze bez `www`.

Po zmianie każdy loguje się od nowa (sesja jest przypisana do domeny), a linki logowania i
zaproszenia wysłane przed zmianą prowadzą na usunięty adres (trzeba wysłać je ponownie). Nie sprawdzono, czy nazwa jest wolna (inne aplikacje, domeny,
znaki towarowe).

## Skąd terminy śmieci (sprawdzone 23.12.2026)

Nie ma rządowego API z terminami: harmonogram ustala każda gmina. Wiele z nich publikuje go w EcoHarmonogramie,
ale jego API jest nieoficjalne i nie znaleźliśmy zgody na użycie, stąd D8.

## Review (23.12.2026, `/review-ff`, backend i frontend osobno): bez blokerów

Poprawione:

- współprowadzący w Rodzinie mógł skasować wpłatę z czasów innego rodzaju mieszkania (`get_payment`);
- wyjście z Rodziny z osobą bez konta (409) i „korekta” rachunku, którego nikt nie dostał; dawne czynsze
  pokoi w Rodzinie widzi tylko prowadzący;
- publikacja i zmiana rodzaju mieszkania czekają na siebie; odbiór usunięty w trakcie przesuwania = 404;
- `.ics`: zmiana jednego wydarzenia przesuwała też inne, odwołany termin wracał, a reguła bez trafień
  albo ogromny plik zawieszały kartę; „odbiór” w nazwie nie oznacza już frakcji Bio;
- strona główna nie obiecuje listy rzeczy do kupienia; polityka opisuje usunięcie imienia osoby bez konta.

Zostaje (świadomie): zaproszenie istniejącego konta pokazuje prowadzącemu jego nazwisko i telefon, bez
limitu prób (S1 i S13 w `docs/SECURITY_AUDIT.md`). Poprawione w Etapie 14 (zadanie 80).

Zadania 62–64 (23.12.2026, backend i frontend osobno): bez blokerów. Poprawione:

- wpłatę dało się dodać dwa razy, gdy okno zamknięto w trakcie zapisu albo gdy kwoty jeszcze się wczytywały;
- przesunięcie tygodnia nie powiadamiało nikogo, a plan mógł nie przyjść albo trafić do osoby, która już tu
  nie mieszka; zapis grafiku w tej samej chwili mógł przywrócić stare daty;
- współprowadzący media nie widział na pulpicie, że sam zalega; wpisy wyłączonej części prowadziły donikąd;
- test migracji zostawiał bazę testową bez najnowszej kolumny; pola pulpitu, których nikt nie czytał.

Zostaje (świadomie): zaznaczając części współprowadzącemu, prowadzący zapisuje dokładnie to, co widzi, więc
rola w wyłączonej części znika. Inaczej ta osoba miałaby uprawnienia, o których prowadzący nie wie.

## Poza zakresem

Pobieranie z API EcoHarmonogramu, subskrypcja kalendarza z adresu URL, płatności online, rozliczanie
„kto zapłacił którą fakturę” między współlokatorami, usuwanie mieszkania z historią.

## Kroki usera

1. `DONATE_URL=https://…` w `backend/.env` lokalnie i na serwerze (puste = link ukryty).
2. `backend\.venv\Scripts\python.exe backend\scripts\init_dev_env.py --example` odświeża
   `backend/.env.example`.
3. Limit logów na serwerze (rok, jak w polityce prywatności): README, „Serwer”, krok 1 (zrobione 23.12.2026).
4. „Zmiana domeny” wyżej.
5. Deploy z migracjami `apartments/0004`–`0006`, `accounts/0007`, `waste/0001`, `notifications/0008`.
   Lokalnie: `manage.py migrate`.
