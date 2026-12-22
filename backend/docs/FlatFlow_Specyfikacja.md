<!-- Wygenerowane z FlatFlow_Specyfikacja_Final.docx (sha256=c3bb54387cb74821bab429ddbff4fd9b35999d17008db7af7709b9ed8b55d300).
     Nie edytuj ręcznie: źródłem prawdy jest .docx. Regeneracja: skill spec-sync. -->

FLATFLOW  •  PLAN PROJEKTU I SPECYFIKACJA TECHNICZNA (FINAL v3.1)
Aplikacja webowa do zarządzania mediami, najmem, wydatkami i organizacją mieszkań

Django 5 + Django Ninja + PostgreSQL 16 + Vue 3 (TS)  |  PL / EN  |  Magic Link  |  Wpłaty częściowe & QR  |  Seed 2026

| Parametr projektu | Finalne ustalenie |
| --- | --- |
| Nazwa aplikacji | FlatFlow (konfigurowalna przez APP_NAME=FlatFlow). |
| Stack technologiczny | Backend: Python 3.12+, Django 5.x, Django Ninja (Pydantic v2, OpenAPI 3), PostgreSQL 16. Frontend: Vue 3 + TypeScript + Vite + Pinia + Vue Router + vue-i18n (PL/EN) + Tailwind CSS + PrimeVue/shadcn-vue + Chart.js (vue-chartjs). |
| Języki (i18n) | Polski (PL, domyślny) oraz Angielski (EN) — pełne tłumaczenie UI, powiadomień In-App, maili i rachunków PDF wg preferencji użytkownika. |
| Model wdrożenia | Start jako prywatny panel właściciela (ALLOW_PUBLIC_SIGNUP=False w .env), z architekturą gotową na wielu właścicieli (multi-tenant po Apartment). Właściciel może być jednocześnie aktywnym mieszkańcem (OWNER_RESIDENT) w jednym lokalu oraz wyłącznie zarządcą zewnętrznym w innym. |
| Zakres MVP | Pełne odwzorowanie arkusza NaKrzywka_Wydatki_Sprzątanko (1).xlsx + ulepszenia: Media (taryfy klonowalne, odczyty, data spisu, podokresy, wykresy, QR/BLIK/PDF, wpłaty częściowe), opcjonalny Najem (indywidualna stawka per pokój/najemca), Wspólne zakupy domowe (kolejka, wyrównanie startowe, przenoszenie różnic między latami), Kalendarz sprzątania (tygodniowy + dniowy, 1 lub wiele osób, zamiany z akceptacją), Serwis i Powiadomienia (In-App + Email). |
| Kierunek wizualny UI | Wyłącznie Light Mode: nowoczesna architektura mieszkaniowa i biophilic design (biel, leśna zieleń #1B4332, szałwia #2D6A4F, szarość betonu) + własne zdjęcie okładkowe lub 1 z 3 motywów SVG per mieszkanie. |
| Rotacja i odcięcie dostępu | Brak definitywnego usuwania lokatorów — archiwizacja pobytu z datą końca i płynna podmiana na nową osobę. Przełącznik właściciela 'Odetnij dostęp po rozliczeniu' (access_revoked) blokuje logowanie zarchiwizowanego lokatora. |
| Pusty pokój i Opt-out | Pusty pokój (wakat): koszty mediów dzielone na aktywnych domowników z automatyczną normalizacją wag pokoi (grzejniki zakręcone). Opt-out (np. Internet/Wi-Fi): wykluczony płaci 0,00 zł, koszt dzielony na pozostałych. |
| Płatności i terminy | Termin płatności domyślnie +7 dni od publikacji rozliczenia (edytowalny). Obsługa wpłat częściowych (UNPAID / PARTIAL / PAID), dane IBAN/BLIK, przycisk kopiowania oraz kod QR ZBP. |
| Zdjęcia i załączniki | W MVP same liczby i opisy tekstowe (bez uploadu zdjęć liczników/paragonów); przewidziane do dodania w Fazie 2. |
| Dane startowe (Seed) | Idempotentna komenda manage.py seed_2026 importująca Sty–Lis 2026 (bez Grudnia) z pliku Excel (w tym 2 osobne wodomierze i luka licznikowa marzec→kwiecień) + 9 zestawów testów pytest. |
| Status dokumentu | FINAL v3.1  •  18 grudnia 2026 r. — gotowy do przekazania agentowi AI. |

## 1. Cel projektu i kluczowe reguły biznesowe

FlatFlow zastępuje rozbudowany arkusz kalkulacyjny (NaKrzywka_Wydatki_Sprzątanko) niezawodną, dwujęzyczną (PL/EN) aplikacją webową do zarządzania wieloma mieszkaniami. Eliminuje łamiące się formuły Excela przy zmianach lokatorów, taryf i wyprowadzkach w trakcie miesiąca, zapewniając pełną przejrzystość dla domowników i wygodę obsługi na telefonie.

- Właściciel jako mieszkaniec lub zewnętrzny zarządca: Właściciel (Owner) może w jednym mieszkaniu (np. 'Na Krzywka') posiadać aktywny pobyt w pokoju (role=OWNER_RESIDENT — partycypuje w mediach, zakupach i sprzątaniu), a w drugim mieszkaniu występować wyłącznie jako administrator zarządzający z zewnątrz (bez udziału w kosztach i grafiku).

- Rotacja lokatorów bez kasowania historii + odcięcie po rozliczeniu: Zakończenie pobytu ustawia end_date i status=ARCHIVED, a na ten sam pokój od kolejnego miesiąca lub dowolnego dnia wskakuje nowa osoba. Gdy lokator jest w pełni rozliczony, właściciel może jednym przełącznikiem (access_revoked=True) odciąć mu dostęp do aplikacji (unieważnienie sesji i blokada Magic Linka dla tego lokalu).

- Wyprowadzka w połowie miesiąca i opcjonalny czynsz najmu: Właściciel podaje liczniki na dzień wyprowadzki, tworząc podokres cząstkowy. Każdy pokój i każdy najemca (Tenancy.monthly_rent) może mieć indywidualną stawkę najmu (różny metraż/standard). Na poziomie okresu rozliczeniowego dostępny jest przełącznik include_rent (domyślnie wyłączony dla zwykłego miesiąca mediów, włączany przy wyprowadzce lub rozliczeniu łącznym).

- Pusty pokój (wakat): Jeżeli pokój nie ma aktywnego najemcy w okresie/podokresie, nie generuje obciążenia na właściciela (grzejniki zakręcone). Koszty mediów dzielą się wyłącznie między aktywnych domowników — wagi aktywnych pokoi są automatycznie normalizowane do 100%, a opłaty osobowe (śmieci) skalują się do liczby aktywnych osób.

- Data spisywania liczników i luki między odczytami: Właściciel jawnie podaje datę spisu (reading_date). Stan 'przed' podpowiada się automatycznie z poprzedniego okresu, ale pozostaje ZAWSZE edytowalny (z miękkim ostrzeżeniem o różnicy, bez blokady — obsługa przerw między pobytami jak marzec→kwiecień 2026). Wymiana licznika na nowy realizowana jest przez dezaktywację starego Meter i dodanie nowego.

- Rezygnacja z wybranych mediów (Opt-out, np. Internet / Wi-Fi): Właściciel może wyłączyć konkretnego lokatora z opłaty za wybrane medium od wskazanej daty. Wykluczony płaci 0,00 zł, a koszt usługi dzieli się na pozostałych korzystających.

- Wersjonowanie, klonowanie taryf i korekty okresów: Media liczone są z wieloskładnikowych taryf (zmienne, stałe proporcjonalne do dni, przeliczniki, VAT). Taryfy można klonować na przyszłe miesiące lub inne mieszkania. Opublikowany/zamknięty okres właściciel może ponownie otworzyć (reopen), poprawić pomyłkę i opcjonalnie wysłać powiadomienie o korekcie.

- Dwie odrębne listy finansowe + mechanika kolejki zakupów: Media/Najem (edytowane przez Ownera, podgląd dla lokatorów) oraz Wspólne zakupy domowe (dodawane przez wszystkich aktywnych) są rozdzielone. Przy dodawaniu nowego lokatora dostępna jest akcja 'Wyrównaj startowo do najniższego salda', a na przełomie roku różnice sald przenoszone są automatycznie jako saldo otwarcia kolejnego roku.

- Termin płatności (+7 dni) i wpłaty częściowe: Każde opublikowane rozliczenie otrzymuje termin płatności due_date (domyślnie +7 dni od publikacji, edytowalny). Właściciel może rejestrować jedną lub wiele wpłat częściowych (statusy UNPAID -> PARTIAL -> PAID), a system liczy kwotę pozostałą do zapłaty i generuje kod QR ZBP na pozostałe saldo.

- Elastyczny kalendarz sprzątania i zamiany z potwierdzeniem: Harmonogram tygodniowy (pon–nd) z domyślnym przypisaniem na cały tydzień, ale z opcją przypisywania osobnych obowiązków na konkretne dni tygodnia dla 1 lub wielu osób. Lokatorzy inicjują zamiany wymagające potwierdzenia drugiej osoby (In-App + Email).

## 2. Stack technologiczny

| Warstwa | Technologia | Uzasadnienie wyboru |
| --- | --- | --- |
| Backend | Python 3.12+, Django 5.x, Django Ninja (Pydantic v2, natywne OpenAPI 3) | Dojrzały ORM i Django Admin, natywna precyzja Decimal, schematy Pydantic v2 generujące czysty kontrakt openapi.json pod TypeScript. |
| Baza danych | PostgreSQL 16 | Integralność relacyjna, typy NUMERIC/Decimal dla kwot i odczytów, JSONB dla snapshotów rozbicia kosztów. |
| Frontend | Vue 3 (<script setup lang="ts">), TypeScript, Vite, Pinia, Vue Router, vue-i18n | Szybkie SPA/PWA w głównym stacku, auto-generowane typy z OpenAPI (openapi-typescript), dwujęzyczność PL/EN. |
| UI i Wykresy | Tailwind CSS + PrimeVue (lub shadcn-vue) + Lucide Icons + Chart.js (vue-chartjs) | Spójny Light Mode (Biophilic Modern UI), responsywne komponenty oraz wykresy zużycia i kosztów rok do roku. |
| Autoryzacja | Passwordless Magic Link (tokeny SHA-256 + sesje HttpOnly cookie + CSRF + rate limiting) | Zero haseł do pamiętania, ochrona przed spamem na endpoint wysyłki linku, natychmiastowe unieważnianie sesji przy access_revoked. |
| Powiadomienia | In-App Notification Center (tabela PostgreSQL) + Django SMTP/API + cron (manage.py) | Lekkie powiadomienia bez Redisa/Celery w MVP: dzwonek w UI + maile PL/EN (przypomnienia, zamiany, nowe rozliczenia). |
| PDF i Kody QR | WeasyPrint (HTML/CSS -> PDF) + segno / qrcode (polski standard QR ZBP) | Dwujęzyczne (PL/EN) rachunki PDF z datą spisu, rozbiciem taryf i kodem QR do szybkiego przelewu bankowego. |
| Testy i jakość | pytest, pytest-django, ruff, mypy, vue-tsc, vitest | 9 obowiązkowych zestawów testów pytest obejmujących regresję Excela 2026 oraz wszystkie przypadki brzegowe. |
| Wdrożenie | VPS Ubuntu, Nginx, Gunicorn, systemd, Docker Compose (dev), .env (ALLOW_PUBLIC_SIGNUP) | Proste utrzymanie na VPS, automatyczne backupy pg_dump i czysty skrypt deploymentu. |

## 3. Role, uprawnienia, autoryzacja i dwujęzyczność (PL/EN)

| Obszar / Moduł | Owner (Właściciel / Admin mieszkania) | Participant (Mieszkaniec / Lokator) |
| --- | --- | --- |
| Mieszkania, motyw i płatności | Tworzenie/edycja mieszkań, zdjęcie okładkowe lub 1 z 3 motywów SVG, dane IBAN/BLIK, domyślny termin płatności (+7 dni), pokoje (metraż, wagi, bazowy czynsz). | Podgląd mieszkania, własnego pokoju oraz danych do przelewu i BLIK-a. |
| Lokatorzy, rotacja i odcięcie | Dodawanie/edycja pobytów (indywidualny czynsz per najemca), archiwizacja, podmiana lokatora (Handover), zaproszenia email, przełącznik 'Odetnij dostęp po rozliczeniu' (access_revoked). | Podgląd aktywnych współlokatorów. Po ustawieniu access_revoked=True brak dostępu do lokalu i brak możliwości zalogowania. |
| Wykluczenia mediów | Włączanie/wyłączanie konkretnych usług dla lokatora (np. opt-out z Internetu / Wi-Fi) od wskazanej daty. | Podgląd swoich aktywnych i wyłączonych mediów. |
| Media: taryfy i liczniki | Pełny CRUD taryf, klonowanie szablonów na przyszłe miesiące/mieszkania, dodawanie i dezaktywacja liczników (wymiana licznika). | Tylko podgląd aktywnych stawek (pełna transparentność). |
| Media, Najem, Wpłaty i Wykresy | Okresy pełne i podokresy (wyprowadzki), data spisu, przełącznik include_rent, ponowne otwarcie okresu (reopen), publikacja, rejestrowanie wpłat częściowych i pełnych, PDF, wykresy. | Podgląd opublikowanych okresów ze swojego pobytu, saldo (wpłacono / pozostało), kod QR ZBP, kopiowanie danych przelewu, PDF (PL/EN), wykresy historii zużycia. |
| Wspólne zakupy domowe | Pełny CRUD wszystkich wpisów, przycisk 'Wyrównaj startowo' przy wprowadzce, akcja zamknięcia roku i przeniesienia różnic sald na nowy rok. | Dodawanie zakupów, edycja/usuwanie własnych wpisów, podgląd narastającego bilansu i kolejki zakupów. |
| Kalendarz sprzątania | Katalog obowiązków/stref, generator rotacji tygodniowej (1 lub wiele osób), przypisania całotygodniowe i dniowe, ręczna edycja, opcja NIKT. | Podgląd kalendarza, odhaczanie swoich obowiązków (DONE), wysyłanie próśb o zamianę oraz potwierdzanie/odrzucanie zamian. |
| Serwis, Powiadomienia i Język | CRUD pozycji serwisowych, oznaczanie wykonania, centrum powiadomień In-App + Email, wybór języka PL/EN. | Podgląd serwisu + oznaczenie wymiany filtra wody, własne powiadomienia In-App + Email, wybór języka PL/EN. |

### Przepływ Magic Link, rate-limiting i flaga ALLOW_PUBLIC_SIGNUP

- Rejestracja właścicieli (ALLOW_PUBLIC_SIGNUP): Zmienna środowiskowa ALLOW_PUBLIC_SIGNUP=False (domyślnie na start) blokuje publiczną rejestrację obcych kont — konta lokatorów powstają wyłącznie przez zaproszenie od istniejącego właściciela. Przestawienie flagi na True odblokowuje publiczny formularz zakładania konta właściciela bez zmian w kodzie.

- Zaproszenie i ponowne logowanie: Zaproszenie generuje token SHA-256 (TTL 24h) i wysyła mail w języku lokatora. Ponowne logowanie wymaga tylko adresu email (TTL 15 min, w trybie DEBUG=True link wypisywany w konsoli). Endpoint POST /api/auth/request-link/ posiada rate-limiting (np. max 3 żądania / 10 min na email i 10 / 10 min na IP).

- Sesja i odcięcie dostępu (access_revoked): POST /api/auth/verify-token/ unieważnia token i otwiera sesję cookie (HttpOnly, Secure, SameSite=Lax, ważna 30 dni) z CSRF. Zaznaczenie access_revoked=True na zarchiwizowanym Tenancy natychmiast blokuje dostęp do mieszkania (403) i — jeśli użytkownik nie należy do żadnego innego aktywnego mieszkania — blokuje kolejne logowania oraz unieważnia aktywne sesje.

## 4. Model danych (Django ORM)

Wszystkie kwoty, stawki, metraże, wagi i odczyty liczników korzystają wyłącznie z DecimalField (PostgreSQL NUMERIC). W MVP pomijamy upload zdjęć liczników i paragonów (pola zdjęciowe trafią do Fazy 2).

### 4.1. Rdzeń, mieszkania, pokoje, płatności i historia pobytów

| Model | Kluczowe pola | Uwagi projektowe |
| --- | --- | --- |
| User | id, email (unique), display_name, preferred_language (pl/en, default='pl'), is_active, created_at | Custom AbstractBaseUser bez hasła. Pole preferred_language steruje językiem UI, maili i PDF. |
| MagicLoginToken | token_hash, user, purpose (LOGIN/INVITE), apartment (null), expires_at, used_at | Jednorazowy token logowania lub zaproszenia. |
| Apartment | id, owner (FK User), name, address, billing_day (default=2), default_payment_due_days (default=7), rent_proration_mode (BY_MONTH_DAYS / ANNUAL_DAILY_RATE), currency (PLN), theme_preset (MODERN_TOWER / FOREST_HOUSE / LOFT), cover_image (null), bank_account_iban, bank_recipient_name, blik_phone, transfer_title_template, created_at | Jednostka izolacji multi-tenant. Zawiera motyw/baner, konfigurację terminu płatności (+7 dni) oraz dane przelewowe/BLIK do QR ZBP. |
| Room | id, apartment, name, area_m2 (Decimal 6,2, null), cost_weight (Decimal 6,4), auto_weight_from_area (bool), base_rent_monthly (Decimal 10,2, null), sort_order, is_active | Metraż, domyślna stawka czynszu za pokój i waga (auto z area_m2 lub ręczna, np. 0.4418). Walidacja sumy wag = 1.0000. |
| Tenancy | id, apartment, room, user, role (OWNER_RESIDENT/TENANT), start_date, end_date (null), monthly_rent (Decimal 10,2, null), status (ACTIVE/SCHEDULED/ARCHIVED), access_revoked (bool, default=False), access_revoked_at (null) | Indywidualny czynsz per najemca (domyślnie kopiowany z Room.base_rent_monthly, edytowalny). Zakończenie pobytu archiwizuje rekord; access_revoked pozwala właścicielowi odciąć dostęp po rozliczeniu. |
| TenancyUtilityExclusion | id, tenancy, utility_service, valid_from, valid_to (null), reason (np. 'Brak dostępu do Wi-Fi') | Opt-out z wybranego medium (np. Internet). Wykluczony płaci 0,00 zł, koszt dzielony na pozostałych. |

### 4.2. Moduł 1: Media, liczniki, taryfy, podokresy i wpłaty częściowe

| Model | Kluczowe pola | Uwagi projektowe |
| --- | --- | --- |
| UtilityService | id, apartment, code (GAS/ELECTRICITY/WATER/TRASH/INTERNET/CUSTOM), name, unit, is_metered, allow_opt_out (bool), sort_order, is_active | Definicja medium w mieszkaniu (dla Internetu domyślnie allow_opt_out=True). |
| Meter | id, utility_service, name, serial_number (null), is_active, installed_at (null), replaced_at (null) | Obsługa wielu liczników dla medium (np. 2 wodomierze) oraz wymiany licznika (dezaktywacja starego + nowy od zera). |
| TariffVersion | id, utility_service, name, valid_from, valid_to (null), vat_rate (Decimal 5,4), conversion_factor (Decimal 10,5), split_method (EQUAL/BY_ROOM_WEIGHT/PER_PERSON/CUSTOM), is_template | Wersjonowana, klonowalna taryfa na przyszłe miesiące lub inne mieszkania bez ruszania historii. |
| TariffComponent | id, tariff_version, name, component_type (VARIABLE_UNIT / FIXED_MONTHLY_PRORATED / FIXED_MONTHLY_FLAT / PER_PERSON), unit_price_net (Decimal 12,6), sort_order | Dowolna liczba składników netto (paliwo, dystrybucja, abonament, mocowa itd.). |
| BillingPeriod | id, apartment, year, month, period_type (FULL_MONTH / PARTIAL_SUBPERIOD / MOVE_OUT), date_from, date_to, days_in_month, reading_date (Date), include_rent (bool, default=False), published_at (null), due_date (Date, null), label, status (DRAFT/PUBLISHED/CLOSED), notes | Obsługuje wiele podokresów w miesiącu. Przełącznik include_rent decyduje, czy okres obejmuje także najem. Po publikacji due_date ustawia się domyślnie na published_at + 7 dni (edytowalne). Możliwość ponownego otwarcia (reopen). |
| UtilityEntry | id, billing_period, utility_service, tariff_version, date_from, date_to, days_count, reading_date (null), manual_quantity (null), calculated_usage, calculated_cost_gross, override_cost_gross (null), split_method_override (null) | Rozliczenie jednego medium w okresie/podokresie z przypiętą taryfą i opcją ręcznej korekty. |
| MeterReading | id, utility_entry, meter, value_before (Decimal 12,3), value_after (Decimal 12,3) | Odczyt licznika. value_before auto-podpowiadane, ale ZAWSZE edytowalne (miękkie ostrzeżenie przy luce między okresami). |
| UtilityParticipantShare | id, billing_period, tenancy, days_present, room_weight_snapshot, effective_weight_snapshot, excluded_services_json, media_breakdown_json, media_total, rent_amount (Decimal 10,2, default=0), manual_adjustment, grand_total, due_date, amount_paid (Decimal 10,2, default=0), remaining_amount (Decimal 10,2), payment_status (UNPAID/PARTIAL/PAID), transfer_title, settled_at (null) | Zamrożone podsumowanie na lokatora z wyliczeniem mediów, opcjonalnego najmu, salda po wpłatach częściowych oraz indywidualnego tytułu przelewu. |
| SharePayment | id, share (FK UtilityParticipantShare), amount (Decimal 10,2), paid_at (Date), payment_method (TRANSFER/BLIK/CASH/OTHER), note, recorded_by (FK User), created_at | Rejestr wpłat częściowych i pełnych. Dodanie/edycja/usunięcie wpłaty atomowo przelicza amount_paid, remaining_amount i payment_status na UtilityParticipantShare. |

### 4.3. Moduł 2, 3 i 4: Zakupy (wyrównanie i przenoszenie roku), Sprzątanie, Serwis i Powiadomienia

| Model | Kluczowe pola | Uwagi projektowe |
| --- | --- | --- |
| SharedExpense | id, apartment, paid_by (FK User), expense_date, billing_year (int), amount (Decimal 10,2), description, entry_type (PURCHASE / JOIN_EQUALIZATION / YEAR_ROLLOVER / ADJUSTMENT), created_by, updated_at | Odrębna lista zakupów domowych. Obsługuje zwykłe zakupy, automatyczne wyrównanie startowe przy wprowadzce nowego lokatora (JOIN_EQUALIZATION) oraz przeniesienie różnic sald do nowego roku (YEAR_ROLLOVER). |
| CleaningDutyType | id, apartment, name, description (checklista), color_hex, icon, is_default, sort_order, is_active | Definiowalny katalog obowiązków/stref per mieszkanie. |
| CleaningScheduleSlot | id, apartment, week_start (poniedziałek), week_end (niedziela), iso_year, iso_week, is_skipped (bool — 'NIKT'), note | Kontener tygodnia (pon–nd) w kalendarzu. |
| CleaningTaskAssignment | id, schedule_slot (FK), duty_type (FK), assigned_date (Date, null — null=cały tydzień; data=konkretny dzień), assigned_users (M2M User), status (PENDING/DONE/SKIPPED), completed_by (null), completed_at (null), note | Domyślnie zadanie na cały tydzień (assigned_date=null), z możliwością przypisania osobnych zadań na wybrane dni tygodnia dla 1 lub wielu osób. |
| CleaningSwapRequest | id, apartment, requester (FK User), target_user (FK User), source_assignment (FK), target_assignment (FK, null), status (PENDING/ACCEPTED/REJECTED/CANCELLED), message, created_at, responded_at | Zamiana dyżuru inicjowana przez lokatora. Wymaga potwierdzenia target_user (In-App + Email); akceptacja podmienia przypisanie. |
| MaintenanceItem | id, apartment, name, last_done_date, interval_days (null), vendor_info, purchase_url, notify_email_enabled, last_notified_at | Zadania serwisowe (filtr wody 90 dni, piec gazowy 365 dni, AirWick, czujniki). |
| Notification | id, recipient (FK User), apartment (null), event_type, title_pl, title_en (lub renderowane w preferred_language), body, action_url, related_object_type (null), related_object_id (null), is_read, read_at, email_sent, email_sent_at, created_at | Centrum powiadomień In-App (dzwonek w UI) zintegrowane z wysyłką maili w języku odbiorcy. |

## 5. Silnik obliczeniowy: media, wakat, najem, wpłaty i kolejka zakupów

```text
Wzory obliczeniowe silnika mediów i najmu (Decimal — apps/utilities/services/calculator.py)
1. KOSZT MEDIUM W OKRESIE / PODOKRESIE:
   Zużycie U = suma(value_after - value_before) ze wszystkich aktywnych liczników medium (lub manual_quantity).
   Netto = suma(VARIABLE_UNIT: price * U * conversion_factor)
         + suma(FIXED_MONTHLY_PRORATED: price * days_count / days_in_month)
         + suma(FIXED_MONTHLY_FLAT: price)
         + suma(PER_PERSON: price * N_aktywnych_nie_wykluczonych)
   Brutto = Netto * (1 + vat_rate)

2. WAKAT (PUSTY POKÓJ) I OPT-OUT (np. Internet / Wi-Fi):
   • Wyznacz aktywne pobyty (Tenancy) w przedziale [date_from, date_to]. Pusty pokój bez aktywnego Tenancy
     nie obciąża właściciela — koszty dzielą się wyłącznie pomiędzy aktywnych domowników.
   • Odfiltruj lokatorów z aktywnym TenancyUtilityExclusion dla danego medium (ich udział = 0,00 zł).
   • Podziel koszt Brutto na pozostały zbiór S:
     - EQUAL: koszt / |S| (lub proporcjonalnie do dni obecności w podokresie).
     - BY_ROOM_WEIGHT: normalizacja wag aktywnych pokoi: w_efektywna(i) = w_i / suma(w_j dla j in S).
   • Largest Remainder Method wyrównuje różnice 0,01 zł tak, aby suma udziałów == Brutto co do grosza.

3. OPCJONALNY NAJEM (gdy BillingPeriod.include_rent = True):
   Dla każdego aktywnego najemcy z ustawionym monthly_rent (różnym per pokój/najemca):
   • BY_MONTH_DAYS (domyślny): monthly_rent * (days_present / days_in_month)
   • ANNUAL_DAILY_RATE: (monthly_rent * 12 / days_in_year) * days_present
   grand_total = media_total + rent_amount + manual_adjustment.

4. WPŁATY CZĘŚCIOWE:
   amount_paid = suma(SharePayment.amount); remaining_amount = max(0, grand_total - amount_paid).
   payment_status = UNPAID (paid == 0) | PARTIAL (0 < paid < grand_total) | PAID (paid >= grand_total).
   Kod QR ZBP generuje się zawsze na bieżącą kwotę remaining_amount.
```

### Mechanika kolejki wspólnych zakupów domowych (wyrównanie startowe i przeniesienie roku)

- Wyznaczanie kolejki zakupów: W danym roku rozliczeniowym (billing_year) system sumuje wszystkie wpisy SharedExpense (PURCHASE + JOIN_EQUALIZATION + YEAR_ROLLOVER + ADJUSTMENT) dla każdego aktywnego mieszkańca. Kolej zakupów przypada osobie z najniższą sumą.

- Wyrównanie startowe przy wprowadzce nowego lokatora: Podczas dodawania lokatora w trakcie roku właściciel może zaznaczyć 'Wyrównaj startowo do najniższego salda'. System automatycznie tworzy wpis SharedExpense (entry_type=JOIN_EQUALIZATION) na kwotę równą aktualnemu minimum wśród aktywnych domowników (np. jeśli Jacek ma 150 zł, a Przemek 120 zł, nowy lokator dostaje startowe 120 zł), dzięki czemu nie musi nadrabiać wydatków sprzed wprowadzki.

- Przenoszenie różnic na nowy rok (Year Rollover): Akcja 'Zamknij rok i przenieś różnice do roku N+1' wylicza bilans każdego aktywnego mieszkańca na koniec roku N, odejmuje wartość minimalną (min_spent = min(salda aktywnych)) i dla każdej osoby z nadpłatą (saldo - min_spent > 0) tworzy w roku N+1 wpis otwarcia (entry_type=YEAR_ROLLOVER) z tą różnicą — dokładnie zachowując sprawiedliwość kolejki zakupów bez pompowania historycznych sum w nieskończoność.

### Konfiguracja taryf z arkusza 2026 (szablony startowe)

| Medium | Obowiązywanie | Składniki netto i przeliczniki | VAT | Podział / Opt-out |
| --- | --- | --- | --- | --- |
| Gaz W-2.12T | Cały 2026 | Zmienne (k = 11.533): 0.239 + 0.05682<br>Stałe proporcjonalne: 15.49 + 8.81 | 23% | BY_ROOM_WEIGHT (44,18% / 29,71% / 26,11%; normalizacja przy wakacie) |
| Prąd G11 (v1) | Sty–Kwi 2026 | Zmienne (k = 1): 0.505 + 0.2486 + 0.00618 + 0.0314<br>Stałe proporcjonalne: 7.25 + 13.98 + 0.02 + 2.66 + 3.84 | 23% | EQUAL (równo na aktywnych) |
| Prąd G11 (v2) | Od Maj 2026 | Te same stawki co v1 (sklonowana taryfa) | 23% | BY_ROOM_WEIGHT (zmiana podziału od maja) |
| Woda i Ścieki (v1) | Sty–Sie 2026 | Zmienna (2 osobne wodomierze): 15.62 zł / m3 | 0% (brutto) | EQUAL |
| Woda i Ścieki (v2) | Od Wrz 2026 | Zmienna (2 osobne wodomierze): 15.69 zł / m3 | 0% (brutto) | EQUAL |
| Śmieci | Cały 2026 | PER_PERSON: 10.80 zł x liczba aktywnych osób | 0% | EQUAL |
| Internet 0,6Gb/s | Cały 2026 | FIXED_MONTHLY_PRORATED: 60.00 zł x (dni / dni_mies.) | 0% | EQUAL (allow_opt_out=True — możliwa rezygnacja) |

## 6. System powiadomień (In-App + Email, w języku PL/EN)

Powiadomienia renderowane są w preferowanym języku odbiorcy (User.preferred_language). Zdarzenia wymagające działania lub płatności trafiają zarówno do panelu In-App (dzwonek w nagłówku), jak i na email; zdarzenia bieżące trafiają wyłącznie do In-App.

| Zdarzenie (Event) | Odbiorca | In-App | Email | Wyzwalacz i zawartość |
| --- | --- | --- | --- | --- |
| Zaproszenie / Magic Link | Zapraszany / Logujący | Nie | Tak | Natychmiast. Jednorazowy link logowania/zaproszenia (rate-limited). |
| Publikacja rozliczenia (lub korekta po reopen) | Rozliczani lokatorzy | Tak | Tak | Kwota do zapłaty (media + opcj. najem), termin due_date (+7 dni), tytuł przelewu, link do podsumowania i PDF. |
| Zaksięgowanie wpłaty (częściowej lub pełnej) | Lokator | Tak | Opcj. | Po dodaniu SharePayment: info o wpłaconej kwocie i pozostałym saldzie (lub status 'Opłacone w całości'). |
| Przypomnienie o zaległej wpłacie | Lokator | Tak | Tak | Cron codzienny: po przekroczeniu due_date (+7 dni), gdy payment_status != PAID (podaje remaining_amount). |
| Prośba o zamianę sprzątania (Swap Request) | Wskazany współlokator | Tak | Tak | Natychmiast. W panelu In-App przyciski [Potwierdź] / [Odrzuć], w mailu link do decyzji. |
| Decyzja ws. zamiany sprzątania | Inicjator (+ info Owner) | Tak | Tak | Po akceptacji/odrzuceniu; akceptacja automatycznie aktualizuje grafik. |
| Przypomnienie o dyżurze sprzątania | Przypisane osoby | Tak | Tak | Cron: niedziela 18:00 (plan na tydzień pon–nd) oraz 08:00 w dniu zadania, jeśli przypisano konkretny dzień. |
| Nowy wspólny zakup / zmiana kolejki | Pozostali aktywni | Tak | Nie | Informacja w dzwonku bez spamowania mailami; wyróżnienie zmiany kolejki zakupów. |
| Alert serwisowy (filtr, piec, czujniki) | Owner + aktywni (wg ust.) | Tak | Tak | Cron codzienny: 7 dni przed terminem i po terminie (z linkiem / telefonem do serwisanta), max co 14 dni do wykonania. |
| Nowa wersja taryfy mediów | Aktywni lokatorzy | Tak | Nie | Informacja przy pierwszej publikacji okresu z nową taryfą (np. woda 15,62 -> 15,69 zł). |

## 7. Kluczowe endpointy REST API (Django Ninja)

| Moduł | Metoda i ścieżka | Rola | Opis działania |
| --- | --- | --- | --- |
| Auth | POST /api/auth/request-link/ \| /verify-token/ \| /signup/ | Public | Magic Link (rate-limited), weryfikacja sesji, opcjonalna rejestracja właściciela (gdy ALLOW_PUBLIC_SIGNUP=True). |
| Auth | GET /api/auth/me/ \| PATCH /api/auth/me/ \| POST /logout/ | Zalogowany | Profil, zmiana preferred_language (pl/en), lista mieszkań, licznik nieprzeczytanych powiadomień. |
| Lokale | CRUD /api/apartments/ + /cover/ | Owner | Mieszkania, baner/motyw SVG, IBAN/BLIK, domyślny termin płatności. |
| Lokale | CRUD /api/apartments/{id}/rooms/ | Owner | Pokoje, metraże (m2), wagi (auto lub ręczne) i bazowy czynsz. |
| Lokale | CRUD /api/apartments/{id}/tenancies/ + /invite/ + /replace/ + /revoke-access/ | Owner | Pobyty (z indywidualnym monthly_rent), zaproszenia, podmiana lokatora, odcięcie dostępu po rozliczeniu. |
| Lokale | CRUD /api/tenancies/{id}/exclusions/ | Owner | Wykluczenia z mediów (np. opt-out z Internetu / Wi-Fi). |
| Media | CRUD /api/apartments/{id}/utilities/ \| /meters/ \| /tariffs/ + /clone/ | Owner | Usługi, liczniki (dodawanie/wymiana), wersje taryf i klonowanie. |
| Media | CRUD /api/apartments/{id}/billing-periods/ + /recalculate/ + /publish/ + /reopen/ | Owner / View | Okresy pełne i podokresy, reading_date, include_rent, due_date, publikacja i ponowne otwarcie do korekt. |
| Płatności | POST /api/shares/{id}/payments/ \| DELETE /api/payments/{id}/ | Owner | Rejestrowanie i korekta wpłat częściowych i pełnych (przelicza remaining_amount i status). |
| Płatności | PATCH /api/shares/{id}/ \| GET .../export-pdf/ \| GET .../payment-qr/ | Owner / View | Korekta ręczna (Owner), eksport PDF (PL/EN) oraz kod QR ZBP na pozostałą kwotę. |
| Analityka | GET /api/apartments/{id}/analytics/utilities/ | Member | Szeregi czasowe kosztów i zużycia fizycznego (m3, kWh) pod wykresy Chart.js. |
| Zakupy | CRUD /api/apartments/{id}/expenses/ + /summary/ + /equalize-join/ + /rollover-year/ | Member / Owner | Odrębna lista zakupów, kolejka zakupów, wyrównanie startowe dla nowego lokatora oraz przeniesienie różnic na nowy rok. |
| Sprzątanie | CRUD /api/apartments/{id}/cleaning-duties/ \| /cleaning-slots/ + /generate-rotation/ | Owner / Member | Katalog obowiązków, kalendarz (tydzień + konkretne dni), generator rotacji. |
| Sprzątanie | PATCH /api/cleaning-assignments/{id}/status/ \| POST /api/cleaning-swaps/ + /respond/ | Member | Odhaczanie wykonania oraz zamiany z akceptacją drugiej strony. |
| Serwis | CRUD /api/apartments/{id}/maintenance/ + /mark-done/ | Owner / View | Zadania serwisowe, kontakty, linki i przypomnienia. |
| Powiadomienia | GET /api/notifications/ \| POST /api/notifications/mark-read/ | Zalogowany | Lista powiadomień In-App, licznik i oznaczanie jako przeczytane. |

## 8. Design System (Light Mode) i widoki Frontendu (Vue 3)

FlatFlow działa w dopracowanym trybie jasnym (Light Mode), inspirowanym nowoczesną architekturą mieszkaniową i naturą (biophilic design): czysta biel, leśna zieleń (#1B4332), botaniczna szałwia (#2D6A4F) i architektoniczne szarości. W górnym pasku znajdują się: przełącznik mieszkań, przełącznik języka [PL | EN] oraz dzwonek powiadomień.

| Rola tokenu | Kolor (HEX) | Zastosowanie w interfejsie |
| --- | --- | --- |
| Tło główne (Canvas) | #F7F9F8 | Jasne, miękkie tło całej aplikacji. |
| Karty i panele (Surface) | #FFFFFF | Białe karty z cienką ramką (#E2E8E5) i delikatnym cieniem. |
| Akcent główny (Primary Forest) | #1B4332 | Przyciski główne (CTA), aktywna nawigacja, nagłówki, branding FlatFlow. |
| Akcent wspierający (Botanical Sage) | #2D6A4F | Hover, ikony, wykresy zużycia, badge 'Opłacone / Wykonane'. |
| Podświetlenie (Leaf Tint) | #E8F3EE | Bieżący tydzień w kalendarzu, nieprzeczytane powiadomienia. |
| Tekst główny / drugorzędny | #111815 | Wysoki kontrast tekstu i liczb (tabular-nums); tekst pomocniczy #5C6B64. |
| Ostrzeżenie / Wpłata częściowa | #D97706 | Status PARTIAL, zbliżający się termin serwisu, oczekująca zamiana. |
| Alert / Zaległość | #DC2626 | Przekroczony due_date, 'Wymienić filtr wody!', błędy walidacji. |

### 7 głównych widoków Vue 3 + TypeScript (Mobile-First)

- 1. Ekran logowania (Magic Link): Branding FlatFlow, przełącznik PL/EN, jedno pole email, opcjonalny link rejestracji (widoczny tylko gdy ALLOW_PUBLIC_SIGNUP=True) i obsługa /auth/magic?token=....

- 2. Dashboard mieszkania: Personalizowana karta okładkowa (własne zdjęcie lub 1 z 3 motywów SVG: Nowoczesny wieżowiec / Dom przy lesie / Loft) + 4 kafelki 'na teraz': ostatnie media i saldo płatności, kolejka zakupów, aktualne i przyszłe sprzątanie, alerty serwisowe.

- 3. Media, Najem, Płatności i Wykresy: Trzy podzakładki: [Rozliczenia] | [Wykresy zużycia] | [Taryfy i liczniki (Owner)]. W rozliczeniach: data spisu liczników, obsługa podokresów wyprowadzkowych, przełącznik 'Uwzględnij czynsz', miękkie ostrzeżenie przy edycji stanu 'przed', przycisk 'Otwórz ponownie do korekty', panel płatności (IBAN, BLIK, Kopiuj, kod QR ZBP na pozostałą kwotę, lista wpłat częściowych i pasek postępu wpłaty) oraz przycisk PDF (PL/EN). W Wykresach: interaktywne wykresy Chart.js kosztów i zużycia fizycznego (gaz m3, prąd kWh, woda m3) rok do roku.

- 4. Zakupy domowe (odrębna lista): Tabela paragonów, przycisk '+ Dodaj zakup', pasek narastającego bilansu, wskaźnik kolejki zakupów oraz dla Ownera przycisk 'Zamknij rok i przenieś różnice do nowego roku'.

- 5. Kalendarz sprzątania: Widoki [Miesiąc] / [Tydzień] / [Lista]. Domyślnie zadania całotygodniowe (pon–nd) + możliwość przypisywania osobnych obowiązków na konkretne dni tygodnia dla 1 lub kilku osób. Odhaczanie DONE oraz przycisk 'Zaproponuj zamianę' (z akceptacją drugiej strony z dzwonka powiadomień lub kalendarza).

- 6. Serwis i Przypomnienia: Pozycje serwisowe (filtr wody z linkiem, AirWick, piec gazowy z telefonem do serwisanta, czujniki), paski postępu i przycisk 'Wykonano dziś'.

- 7. Ustawienia mieszkania (Owner): Baner/motyw, dane do przelewu (IBAN, BLIK, termin +7 dni), pokoje (metraż, wagi, bazowy czynsz), lokatorzy (indywidualny czynsz, 'Wyrównaj startowo zakupy', 'Podmień lokatora', przełącznik 'Odetnij dostęp po rozliczeniu'), wykluczenia mediów (opt-out Wi-Fi) i zaproszenia.

## 9. Specyfikacja seedu z Excela 2026 (manage.py seed_2026)

Idempotentna komenda: python manage.py seed_2026 --file "NaKrzywka_Wydatki_Sprzątanko (1).xlsx" parsuje zakładkę '2026' za okres Styczeń–Listopad 2026 (bez Grudnia, który właściciel doda ręcznie).

- Mieszkanie, pokoje i rotacja 2026: Mieszkanie 'Na Krzywka' (motyw MODERN_TOWER, Owner=Jacek jako OWNER_RESIDENT), 3 pokoje o wagach 0.4418 (Jacek), 0.2971 (Kamil 01.01–30.09 -> ARCHIVED, Przemek od 01.10), 0.2611 (Mikołaj 01.01–31.10 -> ARCHIVED, Remik od 01.11). Dodatkowo Krzysiek i Janek występujący w grafiku sprzątania 2026 mapowani jako historyczni uczestnicy (żeby parser grafiku nie rzucał błędu).

- 2 osobne wodomierze i luka marzec→kwiecień: Parser odczytuje formuły sumujące z komórek wody (np. =461+268.5 -> =464+271.3) i tworzy po 2 osobne rekordy MeterReading (Wodomierz 1 i Wodomierz 2) w każdym miesiącu. Obsługuje naturalną lukę licznikową między marcem (Gaz 3268.0, Prąd 6645.0, Woda 743.9) a kwietniem (3289.9 / 6713.5 / 745.8).

- 11 okresów mediów (Sty–Lis 2026): Wszystkie 5 mediów (Gaz W-2.12T, Prąd G11 v1/v2, Woda v1/v2, Śmieci, Internet z allow_opt_out=True), status PUBLISHED, include_rent=False, reading_date (marzec: 2026-03-27), notatki oraz opłacone udziały referencyjne.

- Zakupy domowe 2026 (4 wpisy, suma 106,00 zł): 2026-01-07 Jacek 31,00 zł (Ręczniki papierowe x6); 2026-01-22 Jacek 16,00 zł (2x pronto do podłóg); 2026-02-02 Jacek 9,00 zł (Odświeżacz powietrza); 2026-03-09 Jacek 50,00 zł (6x8szt).

- Kalendarz sprzątania i Serwis: Domyślny obowiązek całotygodniowy 'Całe mieszkanie' + tygodnie 1–48 z arkusza ('NIKT' -> is_skipped=True) oraz szablony stref (Kuchnia, Łazienka, Korytarz, Śmieci). Pozycje serwisowe: AirWick (2026-09-03), Filtr AQUAPHOR A5 MG (2026-07-07, 90 dni + link), Piec gazowy Termet Termex Eco (2026-01-05, Piotr Gajos 506121510, 365 dni), Czujniki czadu i gazu (2025-12-17).

### Tabela referencyjna do testów regresyjnych pytest (Styczeń–Listopad 2026)

| Miesiąc 2026 | Media razem [zł] | Pokój 1 (44,18%) | Pokój 2 (29,71%) | Pokój 3 (26,11%) | Uwagi / Zmiany |
| --- | --- | --- | --- | --- | --- |
| Styczeń | 1 129,61 | Jacek: 459,89 | Kamil: 348,69 | Mikołaj: 321,03 | Prąd równo (v1) |
| Luty | 941,68 | Jacek: 379,49 | Kamil: 291,98 | Mikołaj: 270,21 | 28 dni |
| Marzec | 457,91 | Jacek: 171,81 | Kamil: 146,23 | Mikołaj: 139,87 | Data spisu: 27.03.2026 |
| Kwiecień | 365,48 | Jacek: 130,03 | Kamil: 119,09 | Mikołaj: 116,36 | Wprowadzka Kamila 10.04; luka liczników |
| Maj | 446,21 | Jacek: 175,76 | Kamil: 139,71 | Mikołaj: 130,74 | Prąd wg metrażu (v2) |
| Czerwiec | 445,46 | Jacek: 175,35 | Kamil: 139,52 | Mikołaj: 130,60 | 30 dni |
| Lipiec | 457,44 | Jacek: 178,95 | Kamil: 143,64 | Mikołaj: 134,86 | 31 dni |
| Sierpień | 433,56 | Jacek: 169,16 | Kamil: 136,29 | Mikołaj: 128,11 | Ostatni mies. wody 15,62 |
| Wrzesień | 417,53 | Jacek: 163,89 | Kamil: 130,92 | Mikołaj: 122,72 | Woda 15,69 zł/m3 (v2) |
| Październik | 660,66 | Jacek: 268,07 | Przemek: 204,24 | Mikołaj: 188,35 | Zmiana lokatora: Przemek |
| Listopad | 920,57 | Jacek: 382,56 | Przemek: 281,57 | Remik: 256,44 | Zmiana lokatora: Remik |

### Obowiązkowe 9 zestawów testów jednostkowych (pytest)

- Test 1 — Regresja 2026: Przeliczenie 11 miesięcy z seedu (w tym 2 wodomierze i luka marzec→kwiecień) z tolerancją <= 0,02 zł oraz suma udziałów == Brutto.

- Test 2 — Wyprowadzka w połowie miesiąca + indywidualny najem: Podokres A (15 dni, 3 osoby, include_rent=True z różnymi cenami pokoi) + podokres B (15 dni, 2 osoby) — proporcjonalny czynsz, skalowanie stałych, przeniesienie stanu licznika.

- Test 3 — Pusty pokój (wakat): 2 aktywne pokoje (44,18% i 26,11%) -> normalizacja wag do 62,85% / 37,15%, śmieci x2, 0 zł na zewnętrznego właściciela.

- Test 4 — Opt-out z Internetu (Wi-Fi): 1 z 3 lokatorów wykluczony z Internetu (60 zł) -> płaci 0,00 zł, pozostałe 2 osoby po 30,00 zł.

- Test 5 — Podmiana lokatora (Handover) i odcięcie dostępu: Archiwizacja z datą 30.09, nowy lokator od 01.10; po ustawieniu access_revoked=True były lokator otrzymuje 403 i nie może wygenerować Magic Linka.

- Test 6 — Wpłaty częściowe i termin płatności (+7 dni): Publikacja ustawia due_date = +7 dni; wpłata 200 zł z 459,89 zł ustawia status PARTIAL i remaining_amount=259,89 zł; druga wpłata 259,89 zł zamyka na PAID; cron przypomina po due_date tylko dla UNPAID/PARTIAL.

- Test 7 — Kolejka zakupów (wyrównanie startowe + przeniesienie roku): Nowy lokator z wyrównaniem dostaje wpis JOIN_EQUALIZATION na najniższe saldo; zamknięcie roku przenosi wyłącznie różnice (saldo - min) do roku N+1.

- Test 8 — Kalendarz sprzątania (tydzień + dni + wiele osób): Zadanie całotygodniowe (assigned_date=null) oraz zadania na konkretne dni tygodnia; poprawna kontrola uprawnień.

- Test 9 — Zamiana sprzątania (Swap Request) + Powiadomienia PL/EN: Prośba o zamianę wysyła Notification + Email w preferred_language odbiorcy; dopiero akceptacja target_user podmienia przypisanie.

## 10. Plan wdrożenia (Roadmapa 5 etapów + Faza 2)

| Etap | Zakres prac | Kryterium ukończenia (Definition of Done) |
| --- | --- | --- |
| Etap 1<br>Fundament, Auth, i18n i Lokale | Monorepo (/backend, /frontend), Docker Compose (PostgreSQL), Django 5 + Django Ninja (Pydantic v2, OpenAPI 3), Magic Link (rate-limited) + ALLOW_PUBLIC_SIGNUP, User (preferred_language), Apartment (baner/motyw, IBAN/BLIK, +7 dni), Room (metraż/wagi/czynsz), Tenancy (indywidualny czynsz, OWNER_RESIDENT, archiwizacja, replace, access_revoked), TenancyUtilityExclusion. | Tworzenie mieszkania, pokoi, zaproszenie lokatora Magic Linkiem, podmiana lokatora, odcięcie dostępu (Test 5), testy uprawnień i rate-limitingu pytest. |
| Etap 2<br>Silnik mediów, Wpłaty, Podokresy i Seed 2026 | Modele taryf, liczników (z wymianą), BillingPeriod (podokresy, reading_date, include_rent, due_date, reopen), UtilityEntry, MeterReading, UtilityParticipantShare, SharePayment. Kalkulator Decimal (wakat, opt-out, Largest Remainder, najem proporcjonalny), klonowanie taryf, komenda seed_2026. | Seed 2026 ładuje Sty–Lis 2026 (z 2 wodomierzami i luką marzec→kwiecień); Testy 1–4 oraz Test 6 przechodzą na zielono. |
| Etap 3<br>Zakupy, Sprzątanie, Powiadomienia, PDF/QR, Wykresy | SharedExpense (kolejka, equalize-join, rollover-year), CleaningDutyType/Slot/Assignment (tydzień+dni) + CleaningSwapRequest, MaintenanceItem, Notification (In-App + Email PL/EN), cron send_reminders, PDF WeasyPrint (PL/EN) + kod QR ZBP (na remaining_amount), endpoint analityki wykresów. | Testy 7–9 przechodzą, działa pełna macierz powiadomień PL/EN, generuje się PDF z poprawnym QR ZBP oraz dane do wykresów. |
| Etap 4<br>Frontend Vue 3 + Biophilic Light UI (PL/EN) | Vite + Vue 3 + TS + Pinia + vue-i18n (PL/EN) + Tailwind/PrimeVue + Lucide + Chart.js + typy OpenAPI. Light Mode Design System, personalizowany baner mieszkania, dzwonek powiadomień z akceptacją zamian, wszystkie 7 widoków (w tym wpłaty częściowe, QR/BLIK, wykresy, kalendarz sprzątania tydzień/dni). | Spójny, dwujęzyczny interfejs PL/EN na desktop i mobile; pełny przepływ Owner i Participant bez błędów vue-tsc i konsoli. |
| Etap 5<br>Testy E2E i Deploy | Dodanie Grudnia 2026 ręcznie przez UI jako test akceptacyjny, smoke-testy E2E, konfiguracja produkcyjna na VPS (Nginx, Gunicorn, systemd, cron, backup pg_dump, ALLOW_PUBLIC_SIGNUP=False). | FlatFlow działa produkcyjnie pod HTTPS z wysyłką maili, powiadomieniami i kopiami zapasowymi bazy. |
| Faza 2<br>(Po wdrożeniu MVP) | Upload zdjęć liczników i paragonów (z opcjonalnym OCR AI), zgłaszanie odczytów przez lokatora do zatwierdzenia, powiadomienia Web Push (PWA) / Telegram, obsługa faktur wyrównawczych i kaucji. | Rozwój iteracyjny bez łamania schematu bazy MVP. |
