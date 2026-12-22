# Etap 8 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Widoczność | `Apartment.residents_see` (`NONE` / `SHARES` / `SHARES_AND_RENTS`, migracja `apartments` 0003); `billing.other_shares()`; `PeriodOut.other_shares: list[OtherShareOut]`; `TenancyOut.resolve_monthly_rent` | właściciel decyduje, co mieszkańcy widzą o innych |
| Wspólny PDF | `apps/core/pdf.py` (czcionki DejaVu przeniesione do `apps/core/fonts/`, kolory, style, `p`, `grid`, `pairs`, `totals`, `footer`, `document`, `money`, `number`, `day`) | rachunek wygląda tak samo, raport używa tych samych klocków |
| Raport | nowa aplikacja `apps/reports` (bez modeli): `services.py` (dane raportu), `report_pdf.py` (treść i układ), `api.py` | `GET /api/apartments/{id}/reports/pdf/` |
| Pulpit | `apps/reports/dashboard.py`, `GET /api/apartments/{id}/dashboard/` (`DashboardOut`) | jedno zapytanie zamiast pięciu |
| Lista mieszkań | `apps/reports/dashboard.py` `overview()`, `GET /api/apartments/overview/` (`ApartmentCardOut`) | przełącznik w pasku górnym |
| Frontend | `views/ReportsView.vue` (`/apartments/:id/reports`), nowy `views/DashboardView.vue`, `components/ApartmentSwitcher.vue`, wybór widoczności w `ApartmentForm`, „Pozostali mieszkańcy” w `PeriodView` | |

`apps/reports` czyta z `utilities`, `expenses`, `cleaning`, `maintenance`, `audit`; nikt nie importuje
`reports`, więc bez cykli importów (pulpit w `apartments` dałby cykl przez `expenses.services`).

Ninja zamienia `{apartment_id}` na `<apartment_id>` (konwerter `str`), więc `/apartments/overview/`
złapałby `get_apartment` routera `apartments`: router `reports` jest rejestrowany w `config/api.py`
**przed** `apartments` (komentarz + test HTTP).

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| R1 | Jedno pole mieszkania `residents_see` (`TextChoices`, domyślnie `NONE`): `NONE` — mieszkaniec widzi tylko swój udział (jak dziś); `SHARES` — także udziały innych w okresie: osoba, dni, wagi, wykluczenia, rozbicie mediów, media razem; `SHARES_AND_RENTS` — dodatkowo czynsz, korekta, razem, wpłacono, pozostało, stan płatności innych i `TenancyOut.monthly_rent` współlokatora. W formularzu natywne radio w `<fieldset>` z opisem każdej opcji (zamiast `UiSegmented`: opisy się nie mieszczą). Mieszkaniec przy `SHARES_AND_RENTS` widzi w swoim rozliczeniu notę, że jego czynsz widzą współlokatorzy | P |
| R2 | `PeriodOut.shares` bez zmian (właściciel: wszystkie, mieszkaniec: własny); nowe `PeriodOut.other_shares: list[OtherShareOut]` (właściciel `[]`, mieszkaniec przy `NONE` `[]`). `OtherShareOut`: zawsze `tenancy_id`, `user_id`, `display_name`, `color_hex`, `days_present`, `room_weight_snapshot`, `effective_weight_snapshot`, `excluded_services`, `media_breakdown`, `media_total`; tylko przy `SHARES_AND_RENTS` (inaczej `null`): `rent_amount`, `manual_adjustment`, `grand_total`, `amount_paid`, `remaining_amount`, `payment_status`; nigdy: `id`, `payments`, `settled_at`, `transfer_title`, `due_date`. Test sprawdza dokładny zestaw kluczy. `/api/shares/{id}/`, PDF rachunku i QR innej osoby dalej 404 | P |
| R3 | Widoczność dotyczy każdego mieszkańca, który widzi okres (także byłego, w okresach, w których miał udział: to ci sami ludzie tego miesiąca). `total_gross` okresu widzą wszyscy jak dotąd | P |
| R4 | Raport: `GET /api/apartments/{id}/reports/pdf/?year=&month=&scope=all\|utilities\|expenses&lang=pl\|en`; `year` 2000–2100, `month` 1–12 (brak = cały rok), `scope` domyślnie `all`, `lang` domyślnie język użytkownika; błędne wartości = 422 `validation_error` (jak `lang` PDF-u rachunku). Każdy członek (`get_membership`), obcy 404, odcięty 403 | P |
| R5 | Media w raporcie: okresy opublikowane (`PUBLISHED_STATES`) z danego miesiąca (wszystkie podokresy) albo roku, widoczne dla użytkownika (`visible_periods`: mieszkaniec — okresy z własnym udziałem). Szkic nie trafia do raportu nawet u właściciela. Tabele: „Okresy” (etykieta, daty, termin, koszt mediów mieszkania), „Koszty mediów” (medium, zużycie, koszt; suma), „Podział na osoby” (suma po okresach dla osoby: dni, media, najem, korekta, razem, wpłacono, pozostało). Komórka, której osoba nie widzi (R1, R2), = „—”; wiersz sumy kolumny = „—”, gdy którakolwiek komórka jest ukryta | P |
| R6 | Zakupy w raporcie: miesiąc = zakupy i korekty z `expense_date` w tym miesiącu (zdarzenia miesiąca; wyrównanie przy wprowadzce i przeniesienie roku to księgowanie roku, bez nich styczeń pokazywałby saldo zeszłego roku); rok = wszystkie wpisy z `billing_year` (księga, jak widok Zakupy). Wpis wyrównania / przeniesienia ma w PDF-ie sam rodzaj (opis systemowy jest dwujęzyczny). Tabele: „Wpisy” (data, osoba, opis albo rodzaj wpisu, kwota; suma) i „Suma na osobę” (grupowanie po płatniku wszystkich wpisów zakresu, malejąco; suma = suma „Wpisów”, także gdy ktoś się wyprowadził). Bez tabeli miesięcy (nie było w wymaganiach). Zakupy widzą wszyscy członkowie, więc sekcja jest jednakowa dla każdego | P |
| R7 | Brak danych = PDF z notą „Brak opublikowanych rozliczeń w tym okresie” / „Brak zakupów w tym okresie”, nie błąd. Nazwa pliku `<app>-<mieszkanie>-raport-2026-11.pdf` (`report` po angielsku; zakres inny niż wszystko dopisany w języku raportu: `-media` / `-zakupy`, `-utilities` / `-expenses`); tytuł w metadanych PDF w języku raportu | P |
| R8 | `apps/core/pdf.py`: klocki układu z `bill_pdf.py` bez zmiany wyglądu rachunku (kolory, marginesy, style, czcionki). Czcionki DejaVu przenoszę do `apps/core/fonts/` razem z licencją i README (zmiana ścieżki, nie treści). `money(value, language)` i `number()` z `bill_pdf.py` trafiają do `core/pdf.py`. `bill_pdf.py` zostaje z treścią rachunku, QR i `render()` | P |
| R9 | „Odblokowanie” miesiąca dla mieszkańców = publikacja okresu (już powiadamia). Szablony `bill_published` i `bill_corrected` dostają linię z **pełnym** adresem raportu miesiąca (`report_url` = `SITE_URL` + `/apartments/<id>/reports?year=&month=`, w kontekście szablonu: treść idzie też e-mailem, Telegramem i WhatsAppem); `PeriodView` ma link „Raport miesiąca”; `ReportsView` czyta `year`, `month` z adresu | P |
| R10 | Pulpit `GET /api/apartments/{id}/dashboard/`, pola niżej. Budżet zapytań stały (test: ta sama liczba dla 1 i wielu okresów / tygodni / pozycji, ≤ 25) | P |
| R10a | Media (dla każdej roli tak samo, jak strona Wykresy: `billing.analytics` z dwóch ostatnich lat z opublikowanym rozliczeniem, wszystkie opublikowane okresy mieszkania, podokresy zsumowane, koszt brutto mediów mieszkania): `latest` (rok, miesiąc, koszt), `previous` (miesiąc kalendarzowo wcześniejszy, `null` bez danych), `change_percent` (1 miejsce, `null` bez poprzedniego albo przy 0), `series` — 6 miesięcy kalendarzowych kończących się na `latest`, koszt `null` dla miesiąca bez rozliczenia (przerwa na wykresie). Właściciel: `draft` (`{id, label}` najnowszego szkicu albo `null`) | P |
| R10b | Płatności, zawsze z okresów opublikowanych (`PUBLISHED_STATES`), jeden helper z R11: mieszkaniec — `own_due` (suma `remaining_amount` własnych udziałów), `own_overdue_count` (termin minął), `own_next` (najstarszy nieopłacony własny udział: `billing_period_id`, `label`, `due_date`, `remaining_amount`, `payment_status`); właściciel — `to_collect` (pozostało z udziałów **innych** osób: własny udział właściciela-mieszkańca nie jest „do odebrania”), `overdue_amount`, `overdue_count`, `paid_count` / `share_count` ostatniego opublikowanego okresu (też bez własnego udziału właściciela). Pola drugiej roli `null`; właściciel-mieszkaniec dostaje oba zestawy | P |
| R10c | Zakupy (rok bieżący): `year_spent` (`PURCHASE` z `billing_year` = rok), `month_spent` (`PURCHASE` z `expense_date` w bieżącym miesiącu), `next_user`, `ranking` (bilans kolejki z `summary()`, malejąco; własny wiersz wyróżniony w UI). Szerokość paska = `max(0, suma) / max` | P |
| R10d | Sprzątanie: `has_duties` (są aktywne rodzaje dyżurów), `weeks` — 4 tygodnie od bieżącego poniedziałku: `week_start`, `week_end`, `planned` (jest slot i: `is_skipped` albo ma dyżury), `is_skipped`, `assignments` (`id`, `duty_name`, `color_hex`, `assigned_date`, `status`, `users`); `unplanned_weeks`; bieżący tydzień `current_done` / `current_total` (bez `SKIPPED`); `my_next` — najbliższy dyżur `PENDING` użytkownika z `week_end >= dziś` (a przy `assigned_date` — `assigned_date >= dziś`), w kształcie `AssignmentOut` jak dyżury tygodni (własny dyżur, te same dane co w `weeks`) | P |
| R10e | Serwis: 3 pozycje z najbliższym `next_due` (zaległe pierwsze): `id`, `name`, `next_due_date`, `days_left`, `state`. Ostatnie zmiany: 5 najnowszych wpisów dziennika (`AuditOut`) | P |
| R11 | Lista `GET /api/apartments/overview/` (mieszkania z `member_apartments`): `id`, `name`, `address`, `is_owner`, `role`, `theme_preset`, `residents_count` (osoby z pobytem obejmującym dziś; `null` dla `FORMER`), `amount` (właściciel: do odebrania od innych; mieszkaniec: do zapłaty — R10b), `overdue` (ta sama reguła: właściciel — udziały innych po terminie, mieszkaniec — własne), `next_cleaning` (własny `my_next` z R10d). Rola: właściciel — `OWNER_RESIDENT` przy pobycie obejmującym dziś, inaczej `OWNER`; mieszkaniec — `TENANT` przy pobycie trwającym albo przyszłym, `FORMER` gdy wszystkie się skończyły. Bez okładki (miniatura = gradient motywu, bez pobierania pliku do 5 MB). Stała liczba zapytań (zapytania zbiorcze z `apartment__in`) | P |
| R12 | `ApartmentSwitcher` na `UiDropdown`: przycisk z nazwą bieżącego mieszkania i rolą (`aria-expanded`, nazwa dostępna = „Mieszkania:” + widoczny tekst); panel `sm:w-[22rem] max-h-[70dvh] overflow-y-auto`, na telefonie (`UiDropdown sheet`) na całą szerokość pod paskiem górnym, z kartami-linkami (Tab i Enter natywnie, jak `UiMenu`; bez strzałek), bieżące `aria-current="page"`, Esc zamyka i oddaje fokus. Karta: gradient motywu, nazwa, rola, adres, liczba mieszkańców, kwota (do zapłaty / do odebrania / rozliczone; czerwony tag „po terminie”), najbliższe sprzątanie. Lista ładuje się przy otwarciu (szkielety); błąd = same nazwy z `me.apartments`. Przycisk „+” nowego mieszkania bez zmian | P |
| R13 | `ReportsView` w nawigacji mieszkania (`FileText`, na telefonie w „Więcej”), dla wszystkich członków. Formularz: Miesiąc / Rok (`UiSegmented`), rok (bieżący i 4 poprzednie), miesiąc (nazwy z `calendar.ts`), zakres, język (domyślnie język UI); domyślnie poprzedni miesiąc (w styczniu: grudzień poprzedniego roku). „Pobierz PDF” = zwykły link `<a href>` do API, jak PDF rachunku w `SharePanel` | P |

## Makieta pulpitu (R10, zadanie 27)

Desktop (≥ xl, siatka 3 kolumny, szerokie kafle `xl:col-span-2`; przy `lg`–`xl` pasek boczny
zostawia za mało miejsca na 3 kolumny, więc 2 jak na tablecie):

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ [okładka albo motyw]  Na Krzywka · ul. Krzywa 1 · Właściciel                  │ ApartmentCover
└──────────────────────────────────────────────────────────────────────────────┘
┌─ ⚡ Media ───────────────────────── Wykresy → ┐ ┌─ 💳 Do zapłaty ─────────┐
│ Listopad 2026                                   │ │ 152,30 zł               │
│ 459,89 zł     ▲ 12,4 % względem października     │ │ najstarszy: 10/2026     │
│ ▂ ▃ ▅ _ ▆ █   słupki 6 miesięcy (ostatni Forest) │ │ termin 09.11 [Po terminie (1)]
│ cze lip sie wrz paź lis   (wrz bez rozliczenia)  │ │ Szczegóły →             │
└─────────────────────────────────────────────────┘ └─────────────────────────┘
┌─ 🧹 Sprzątanie ─────────────────── Kalendarz → ┐ ┌─ 🛒 Zakupy ── Zakupy → ┐
│ Twoja kolej: Łazienka · ten tydzień             │ │ Kupuje: ● Ola           │
│ Ten tydzień: 1 z 3 zrobione                     │ │ Wydano w 2026 1 234,56  │
│ 22.12–28.12  Łazienka ● Ola · Kuchnia ● Jan     │ │ W grudniu       120,00  │
│ 29.12–04.01  Łazienka ● Jan · Kuchnia ● Ola     │ │ Bilans kolejki          │
│ 05.01–11.01  tydzień pominięty                  │ │ ● Jan   ██████  450,00  │
│ 12.01–18.01  niezaplanowany        [Zaplanuj]   │ │ ● Ola   ████    380,00  │
└─────────────────────────────────────────────────┘ └─────────────────────────┘
┌─ 🕘 Ostatnie zmiany ───────────────────────────┐ ┌─ 🔧 Serwis ── Serwis → ┐
│ ● Ola · Zakupy · dodano „Papier” · 2 godz. temu │ │ Filtr wody  [Wkrótce]   │
│ ● Jan · Serwis · wykonano „Kocioł” · wczoraj    │ │   za 3 dni · 25.12      │
│ … (5 wpisów)                                    │ │ Kocioł      15.01.2027  │
└─────────────────────────────────────────────────┘ └─────────────────────────┘
```

Właściciel zamiast „Do zapłaty” widzi „Do odebrania”: kwota `to_collect`, „Opłacone: 2 z 3” (ostatni
okres), „Po terminie: 2 udziały (320,00 zł)” (czerwony tag) albo „Wszystko rozliczone”, link do
rozliczeń; przy szkicu: „Szkic 12/2026 czeka na publikację” z linkiem. Właściciel-mieszkaniec widzi
„Do odebrania”, a pod nim własne „Do zapłaty”. Przycisk „Zaplanuj” (tylko właściciel, gdy
`has_duties` i `unplanned_weeks > 0`) prowadzi do kalendarza sprzątania. „Szczegóły →” w „Do
zapłaty” prowadzi do `own_next.billing_period_id`.

Telefon (< sm, jedna kolumna, kolejność od tego, co pilne): okładka (niższa), Do zapłaty / Do
odebrania, Sprzątanie (najpierw „Twoja kolej”), Media (wykres pełnej szerokości, wysokość 8 rem),
Zakupy, Serwis, Ostatnie zmiany. Kolejność DOM = telefon.

Tablet i mały desktop (sm–xl, 2 kolumny, klasy `sm:order-*`): [Do zapłaty | Zakupy], [Sprzątanie
na 2 kolumny], [Media na 2 kolumny], [Serwis | Ostatnie zmiany]. Desktop ≥ xl (`xl:order-*`):
[Media ×2 | Do zapłaty], [Sprzątanie ×2 | Zakupy], [Ostatnie zmiany ×2 | Serwis]. Kolejność Tab
na tablecie / desktopie różni się od wizualnej (DOM = telefon): świadomy kompromis, każdy kafel ma
nagłówek `h2`.

Dane kafli: Media — `utilities`; Do zapłaty / Do odebrania — `payments`; Sprzątanie —
`cleaning`; Zakupy — `expenses`; Serwis — `maintenance`; Ostatnie zmiany — `activity` (autor z
kolorem, moduł, akcja, nazwa obiektu, czas względny `Intl.RelativeTimeFormat`).

Stany: ładowanie — każdy kafel ze szkieletem (`DashboardTile loading`); błąd — `UiAlert` nad
kaflami z „Spróbuj ponownie”, kafle ukryte; puste — Media „Brak opublikowanych rozliczeń”
(właściciel bez szkicu: link „Utwórz rozliczenie”), Do zapłaty „Wszystko opłacone”, Do odebrania
„Wszystko rozliczone”, Sprzątanie: bez rodzajów dyżurów „Sprzątanie nie jest używane” (bez
„Zaplanuj”), bez własnego dyżuru „Brak Twoich dyżurów”, tydzień pominięty „Tydzień pominięty”
(zamiast „0 z 0”), Zakupy „Brak zakupów w tym roku” (ale „Kupuje” zostaje, gdy `next_user`), Serwis
„Brak terminów”, Ostatnie zmiany „Brak zmian”.

Dostępność i kolory: wykres `role="img"` z `aria-label` (6 miesięcy i kwoty słownie); zmiana %:
strzałka Amber (`▲`, wzrost kosztu) albo Botanical Sage (`▼`, spadek), tekst `text-ink` (kontrast
AA); bez poprzedniego miesiąca linii nie ma. Kwoty `tabular-nums`, liczby z API zostają stringami
(`Number()` tylko dla Chart.js).

## Review makiety (zadanie 22)

`flatflow-review` w roli właściciela produktu: 7/10, 21 uwag. Przyjęte i wpisane wyżej: kolizja
ścieżki `overview/` (router `reports` przed `apartments`), reguła `overdue` per rola, `residents_count`
zamiast listy, jawny zestaw pól `OtherShareOut`, Media jak strona Wykresy (`analytics`) dla
każdego, seria 6 miesięcy kalendarzowych z przerwami, płatności tylko z opublikowanych i pola
`own_next`, tygodnie sprzątania w kontrakcie i `my_next` bez przeszłości, zakupy bez `my_total`,
układ tabletu `sm:order-*` i 3 kolumny od `xl`, dostępność wykresu i kontrast, brakujące stany
(szkic, brak dyżurów, tydzień pominięty), pełny `report_url` w powiadomieniu, suma na osobę po
płatniku bez tabeli miesięcy, jedna opcja widoczności zamiast dwóch flag (+ nota dla mieszkańca),
przełącznik z linkami zamiast strzałek i bez miniatur okładek, domyślny miesiąc w styczniu i link
bez `download`, nazwa pliku z mieszkaniem, kolejność ról, szersze testy pulpitu. Odrzucone: brak.

| ID | Decyzja po review kodu (zadanie 29) | Status |
|---|---|---|
| R14 | Tabela „Podział na osoby” w raporcie: kwoty bez waluty, waluta w nagłówku („Podział na osoby (zł)”) — 8 kolumn na A4, kwoty od 1 000 zł inaczej łamały się na dwie linie. Pozostałe tabele z walutą przy kwocie | P |
| R15 | Pulpit po zmianie mieszkania czyści dane poprzedniego (szkielety albo błąd nowego, nigdy kwoty starego). Kafel „Ostatnie zmiany” bez linku w nagłówku (`DashboardTile.to` opcjonalne), każdy wpis prowadzi do swojego modułu. Zmiana % formatowana ze stringa (`fixed()`), 0 bez strzałki | P |

## Review kodu (zadanie 29)

`flatflow-review`: 8/10, bez blokerów, bez wycieku cudzych czynszów ani IDOR. Potwierdzone i poprawione:

- Pulpit pokazywał kafle poprzedniego mieszkania po przełączeniu (ta sama instancja widoku, stare `data`); przy błędzie na stałe (R15, test vitest).
- Przycisk przełącznika: `aria-label` zasłaniał widoczną nazwę, zbędne `aria-haspopup`; panel na telefonie mógł wyjść poza ekran przy krótkiej nazwie (`UiDropdown sheet`, zrzut obejrzany).
- Raport: za wąskie kolumny kwot (R14); opis systemowy wyrównania / przeniesienia doklejany do rodzaju wpisu; raport miesiąca liczył przeniesienie roku i wyrównanie (R6 zawężone, test).
- `paid_count` / `share_count` liczyły własny udział właściciela-mieszkańca, a `to_collect` nie (ujednolicone).
- `analytics` czytało całą historię: teraz dwa ostatnie lata z rozliczeniem.
- `ApartmentOut.residents_see` jako enum (typ TS z literałami); radio w `<fieldset>` zamiast `role="radiogroup"`; `ReportsView` reaguje na zmianę `?year=&month=` i pokazuje rok spoza 5 ostatnich.
- Testy: 403 `access_revoked` na `dashboard/` i `reports/pdf/`, odcięty mieszkaniec bez mieszkania w `overview/`, klucze płatności mieszkańca przez HTTP, ta sama liczba zapytań `overview/` dla 1 i 2 mieszkań.
- `.gitattributes`: `*.ttf binary`.
- Dokument: R1 (radio), R10d (`my_next` jako `AssignmentOut`), R12 (arkusz na telefonie).

Odrzucone: brak (uwaga o `Number()` dla szerokości pasków: `frontend.md` na to pozwala, zmieniony tylko tekst zmiany %).

## Podsumowanie etapu (22.12.2026)

Powstało: wybór widoczności rozliczeń innych mieszkańców (R1–R3), raport PDF miesiąca / roku z mediami i zakupami w PL / EN dla każdego członka, z linkiem w powiadomieniu o rachunku (R4–R9, R14), wspólne klocki PDF w `apps/core/pdf.py`, nowy pulpit z jednego zapytania (R10, R15) i przełącznik mieszkań z danymi (R11, R12), strona Raporty (R13).

Bramka (PostgreSQL 19 z `backend/.env`): ruff 0, format 0, mypy 0 (153 pliki), pytest 245 passed, frontend: vitest 61 passed + build, E2E 1 passed; zrzuty `pytest -m screens e2e` (pulpit właściciela i lokatora, przełącznik, raporty; desktop i telefon) obejrzane.

Do potwierdzenia: R1–R15 (wszystkie P). Kroki usera: brak nowych (bez nowych kluczy `.env` i zależności); po deployu obejrzeć pulpit i pobrać raport.
