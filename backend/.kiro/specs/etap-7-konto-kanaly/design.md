# Etap 7 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Profil | `User.last_name`, `User.phone` (E.164), `accounts/schemas.py` `Phone`, `LastName` | wymagane w nowych formularzach, prywatne |
| Preferencje | `notifications.NotificationSettings` (OneToOne), `GET/PATCH /api/notifications/settings/` | kategorie × kanały |
| Kolejka | `notifications.NotificationDelivery`, komenda `deliver_notifications`, timer `${SERVICE}-deliver` (co minutę) | Telegram i WhatsApp z ponowieniami |
| Telegram | `apps/notifications/telegram.py` (`urllib.request`), `/api/notifications/telegram/…` | łączenie `/start <kod>` przez `getUpdates` |
| WhatsApp | `apps/notifications/whatsapp.py` (CallMeBot), `apps/core/crypto.py` (MultiFernet), `/api/notifications/whatsapp/…` | numer i klucz zaszyfrowane |
| Przekazanie | `apartments.OwnershipTransfer`, `/api/apartments/{id}/transfer/`, `/api/ownership-transfers/` | akceptacja odbiorcy |
| Usunięcie konta | `apps/accounts/deletion.py` (`blockers`, `request_deletion`, `confirm_deletion`, `delete_account`); `/api/auth/me/deletion/`, `/api/auth/me/delete-request/`, `/api/auth/delete-account/`; `person_name()` | anonimizacja |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| K0 | Dokumentacja dostawców sprawdzona z wiedzy, bez dostępu do sieci (agent nie ma narzędzia WWW, a `curl` jest zablokowany): Telegram Bot API `sendMessage` (POST JSON `chat_id`, `text`), `getUpdates` (`offset`, `timeout=0`, `allowed_updates=["message"]`), link `https://t.me/<bot>?start=<kod>` (kod do 64 znaków `A-Za-z0-9_-`), błąd = `{"ok": false, "error_code", "description"}` (403: bot zablokowany, 429: `retry_after`). CallMeBot: `GET https://api.callmebot.com/whatsapp.php?phone=…&text=…&apikey=…`, aktywacja wiadomością „I allow callmebot to send me messages” na numer bota, odpowiedź tekstowa. Każdy dostawca = jedna funkcja `send()` łatwa do poprawienia | Q (user weryfikuje na serwerze) |
| K1 | Preferencje `NotificationSettings` (OneToOne z User, CASCADE; brak wiersza = domyślne): dla kanałów `email`, `telegram`, `whatsapp` lista włączonych kategorii (`BILLS`, `EXPENSES`, `CLEANING`, `MAINTENANCE`, `ACCOUNT`). Mapa zdarzenie → (kategoria, ważne) w `notifications/services.py`; ważne: `BILL_PUBLISHED`, `BILL_CORRECTED`, `PAYMENT_OVERDUE`, `CLEANING_WEEK`, `CLEANING_DAY`, `SWAP_REQUESTED`, `SWAP_DECIDED`, `MAINTENANCE_DUE`, `OWNERSHIP_OFFERED`, `OWNERSHIP_DECIDED`. Kanały zewnętrzne dostają tylko ważne. Parametr `email=` wywołań zostaje jako „zdarzenie zasługuje na e-mail” (np. `SWAP_DECIDED` do właściciela spoza zamiany: bez maila, jak dziś); e-mail wychodzi, gdy `email=True` i kategoria włączona (domyślnie wszystkie = jak dziś). Telegram i WhatsApp po podłączeniu włączone dla wszystkich kategorii ważnych zdarzeń (także tych bez e-maila: telefon to kanał, który użytkownik wybrał sam). `MaintenanceItem.notify_email_enabled=False` wyłącza wszystkie kanały zewnętrzne dla tej pozycji | P |
| K2 | Kolejka `NotificationDelivery` (`notification` CASCADE, `channel` `TELEGRAM`/`WHATSAPP`, `status` `PENDING`/`SENT`/`FAILED`, `attempts`, `next_attempt_at`, `last_error` — sam kod błędu, bez URL-a i sekretów, `sent_at`). Ponowienia po 1, 5 i 30 min, potem `FAILED` (razem 4 próby). Wysyła `manage.py deliver_notifications [--now]` z timera `${SERVICE}-deliver.timer` co minutę (zatrzymywany na czas deployu jak przypomnienia). E-mail zostaje synchroniczny | P |
| K3 | Telegram bez webhooka: `getUpdates` w każdym przebiegu `deliver_notifications` i w `POST /api/auth/me/telegram/check/` obsługuje `/start <kod>`; kod jednorazowy (SHA-256 w bazie, TTL 15 min, przypisany do użytkownika, nowy unieważnia stary). Bot odpowiada „Połączono z FlatFlow” w języku użytkownika. 403 przy wysyłce odłącza kanał (`telegram_chat_id` = puste). Ustawienia `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_NAME` (puste = kanał wyłączony, UI go nie pokazuje). Token nigdy w logach ani w `last_error` | P |
| K4 | `cryptography` (MultiFernet) w `apps/core/crypto.py`, klucze `FIELD_ENCRYPTION_KEYS` (lista po przecinku, pierwszy szyfruje, reszta tylko odszyfrowuje: rotacja). Numer i klucz CallMeBot jako jeden zaszyfrowany blok JSON w `NotificationSettings.whatsapp_secret`. API zwraca tylko `whatsapp_connected` i ostatnie 3 cyfry numeru. `check --deploy` E008 przy braku klucza. `init_dev_env.py` generuje klucz dev biblioteką standardową. Zależność zatwierdzona z góry przez usera (runtime) | U (zależność) / P (reszta) |
| K5 | `OwnershipTransfer` (`apartment`, `from_user`, `to_user`, `status` `PENDING`/`ACCEPTED`/`REJECTED`/`CANCELLED`, `created_at`, `responded_at`); ograniczenie: jedno `PENDING` na mieszkanie; limit 5 propozycji na dobę na właściciela. Odbiorca z `get_or_create_user` (nowe konto: imię, nazwisko, telefon, język wymagane). `OWNERSHIP_OFFERED` (In-App + e-mail; nowe konto dostaje link logowania 24 h jak przy zaproszeniu). Akceptacja w transakcji z blokadą mieszkania: `owner` = odbiorca; IBAN, odbiorca przelewu, BLIK, szablon tytułu wyczyszczone; trwający lub przyszły pobyt starego właściciela `OWNER_RESIDENT` → `TENANT`; trwający lub przyszły pobyt odbiorcy → `OWNER_RESIDENT`; kolor odbiorcy przez `ensure_apartment_user_color`. Rozliczenia i wpłaty bez zmian. `OWNERSHIP_DECIDED` do starego właściciela, `ACTIVITY` do członków. Stary właściciel bez pobytu traci dostęp (`member_apartments`) | P |
| K6 | Usunięcie konta: `POST /api/auth/me/delete-request/` (409 z listą przeszkód albo 204 i mail z linkiem `MagicLoginToken.Purpose.DELETE`, 15 min) i `POST /api/auth/delete-account/ {token}` (zalogowany ten sam użytkownik, CSRF). Przeszkody: `account_has_tenancy`, `account_owns_apartments`, `last_superuser`. Anonimizacja w transakcji: anuluj oczekujące zamiany i przekazania, usuń puste własne mieszkania (`delete_apartment`), `display_name` zostaje, `last_name` i `phone` puste, e-mail `removed-<pk>@removed.invalid`, `removed_at = now`, `is_active`, `is_staff`, `is_superuser` = False; usuń własne powiadomienia, tokeny, `NotificationSettings`; `end_sessions` i wylogowanie. Teksty cudzych powiadomień zostają | U |
| K7 | `User.last_name` (100, blank), `User.phone` (16, blank, E.164 `^\+[1-9]\d{7,14}$`, spacje i myślniki usuwane). Wymagane w `SignupIn`, `TenancyCreateIn`, `ReplaceIn` i w przekazaniu na nowe konto. Istniejące konto: tylko puste pola uzupełniane. Widoczne tylko dla właściciela i samej osoby (`TenancyOut`, `MeOut`), edycja w `MePatch`. Telefon podpowiada się jako numer WhatsApp | U |
| K8 | `person_name(user, language)` w `apps/accounts/naming.py`: imię, a przy `removed_at` dopisek „(usunięty użytkownik)” / „(deleted user)”. Język: oglądającego w schematach (`request.user.preferred_language`), `lang` w PDF, odbiorcy w powiadomieniach i mailach. Frontend bez zmian | U |
| K9 | Istniejące konta bez nazwiska i telefonu: baner w `AppShell` → „Moje konto”; bez blokady. Właściciel uzupełnia tylko puste pola lokatora (`TenancyPatch.last_name` / `phone`, 409 `profile_field_set` przy wypełnionym) | U (baner) / P (pola właściciela) |
| K10 | Ścieżki kanałów w routerze `notifications` (aplikacja, która je trzyma), nie pod `/api/auth/me/`: `GET/PATCH /api/notifications/settings/`, `/api/notifications/telegram/…`, `/api/notifications/whatsapp/…`. Kategoria Zakupy nie jest pokazywana w UI (nie ma ważnych zdarzeń zakupów: spec „bez spamu e-mail”), zostaje w modelu | P |
| K11 | Przekazanie: nowe konto odbiorcy nie dostaje osobnego linku zaproszenia; mail `OWNERSHIP_OFFERED` prowadzi do `/notifications`, a logowanie idzie zwykłym Magic Linkiem (konto już istnieje). Brak wpisu w dzienniku zmian (moduł `APARTMENT` nie powstał: `ACTIVITY` „nowy właściciel” do członków i `OWNERSHIP_DECIDED` do starego właściciela wystarczają). Odbiorca spoza mieszkania zostaje właścicielem bez pobytu; stary właściciel bez pobytu traci dostęp od razu. Formularz pyta o imię / nazwisko / telefon zawsze opcjonalnie, a backend odpowiada `transfer_needs_person`, gdy adres nie ma konta (owner dowiaduje się, czy konto istnieje — jak przy zaproszeniu) | P |
| K12 | Wysyłka WhatsApp testowa synchronicznie (użytkownik widzi wynik): 3 próby na 10 minut liczone w `NotificationSettings.whatsapp_tests`; błąd dostawcy = 502 `whatsapp_failed` (kod błędu tylko w logu). Odpowiedź CallMeBot zawierająca „apikey … invalid” odłącza kanał przy wysyłce z kolejki | P |
| K13 | Usunięcie konta, szczegóły: przeszkoda `account_has_tenancy` = pobyt niezarchiwizowany i niezakończony (zarchiwizowany z datą końca w przyszłości nie blokuje: właściciel zdecydował); `account_owns_apartments` = własne mieszkanie z pobytami, okresami albo zakupami; puste znika (`delete_apartment`). Zaległe udziały nie blokują (dług zostaje widoczny pod imieniem z dopiskiem). Link `DELETE` ma TTL logowania (15 min) i limit `request-link/` (`check_rate_limit`); token logowania nie usuwa konta, token usunięcia nie loguje. Usunięte konto nie zajmuje już koloru w mieszkaniu i nie dostaje `ACTIVITY`. Logika w `apps/accounts/deletion.py` (cykl importów z `apartments.services`). `person_name` objęło: pobyty, `owner_name`, płatnika zakupu, bilans zakupów (język z `/summary`), udziały, osoby sprzątania i zamian, przekazania, dziennik (autor i `people`), opis zmian w `ACTIVITY`, PDF rachunku. QR: odbiorca to zawsze aktywny właściciel (właściciel nie może usunąć konta z mieszkaniem z historią) | P |
| K14 | Przekazanie, szczegóły po review: rola podąża za właścicielem we **wszystkich** pobytach (także zarchiwizowanych: nowy właściciel może odciąć byłego, `invite` i `revoke-access` sprawdzają osobę, nie rolę pobytu); trwające i przyszłe pobyty nowego właściciela dostają `monthly_rent = None` (nie płaci czynszu sobie). Konto założone dla odrzuconej propozycji zostaje (bez mieszkania; może je usunąć samo). Każda próba przekazania liczy się do limitu 3 / 10 min (`check_rate_limit("transfer:<pk>")`) i 5 / dobę, sprawdzanych przed wyszukaniem adresu | P |
| K15 | Kolejka dostaw po review: brak konfiguracji serwera (`telegram_disabled`, `encryption_disabled`) to błąd przejściowy (ponowienie, kanał zostaje); trwały tylko błąd użytkownika (bot zablokowany, brak czatu, klucz nie do odczytania — wtedy odłączenie). Każdy wyjątek jednego wiersza = nieudana próba z kodem `error_<Typ>` (bez treści wyjątku). „Sprawdź połączenie” czyta 1 stronę `getUpdates` tylko przy ważnym kodzie użytkownika; awaria Telegrama = 503 `telegram_unavailable`. Łączy się tylko czat prywatny (`chat.type == "private"`) | P |

## Review (zadanie 21)

`flatflow-review`: 7/10, 3 blokery. Wszystkie poprawione:

- **Wyścig przekazania** (anulowanie i akceptacja naraz): `_close` warunkowym `UPDATE … WHERE status=PENDING` pod blokadą mieszkania; `respond_transfer` blokuje też wiersz odbiorcy (usunięcie konta czeka). Test: anulowana propozycja → 404.
- **Byłego właściciela nie dało się odciąć** (jego pobyt miał rolę `OWNER_RESIDENT`): rola podąża za właścicielem w każdym pobycie, `invite` / `set_access_revoked` porównują osobę z `apartment.owner_id` (K14). Test: archiwizacja i odcięcie po przekazaniu.
- **Rejestracja uzupełniała cudzy profil** (nazwisko, telefon istniejącego konta): `signup` nie zmienia istniejącego konta. Test.

Potwierdzone i poprawione uwagi z optymalizacji:

- `delete_apartment`: sprawdza też zakupy, `ProtectedError` → 409, plik okładki usuwany w `on_commit` (test).
- `consume_token(..., user=)`: cudzy token usunięcia nie jest zużywany; `delete_account` blokuje wiersz konta i superuserów (dwóch ostatnich superuserów naraz).
- `offer_transfer`: oczekująca propozycja i limity przed wyszukaniem adresu, limit 3 / 10 min (K14); test limitów przepisany.
- `update_tenancy`: 409 `account_removed` dla usuniętego konta (test).
- Kolejka i Telegram (K15): `http.client.HTTPException` jako błąd sieci w obu klientach, odpowiedź Telegrama nie-słownik = `telegram_bad_answer`, kolejność `next_attempt_at, id`, bez dodatkowego potwierdzającego `getUpdates` (for/else), komenda nie pada na nieoczekiwanym błędzie `getUpdates` (testy).
- Frontend `decide`: brak propozycji (rozstrzygnięta gdzie indziej) = nic, bez wyjątku.
- Dokumentacja: README §7 (rotacja: stary klucz zostaje, dopóki dane nie są zapisane na nowo), komentarz `deploy.sh` (klucz wymagany, E008), komentarz `test_profile.py`.
- Przy okazji: `members()` sortuje po `pk` (kolejność `DISTINCT` na PostgreSQL była niestała, test `ACTIVITY` raz padł).

Odrzucone:

- `select_for_update(skip_locked=True)` w `deliver_due`: timer to usługa oneshot `systemd`, dwa przebiegi naraz nie startują.
- Komenda `MultiFernet.rotate` (przeszyfrowanie): poza zakresem; README opisuje rotację bez niej. Do zrobienia, gdy rotacja będzie potrzebna.
- `to_name` w odpowiedzi 201 przekazania ujawnia imię istniejącego konta: zaakceptowane w K11 (jak zaproszenie).

## Podsumowanie etapu (22.12.2026)

Powstało: nazwisko i telefon (K7, K9), preferencje kanałów (K1), kolejka dostaw z Telegramem (K2, K3) i WhatsAppem przez CallMeBot z szyfrowaniem (K4), przekazanie mieszkania (K5, K14), usunięcie konta z anonimizacją i `person_name` (K6, K8, K13).

Bramka (PostgreSQL 19 z `backend/.env`): ruff 0, format 0, mypy 0 (142 pliki), pytest 228 passed, frontend: vitest 51 passed + build, E2E 1 passed.

Do potwierdzenia: K1–K5, K9 (pola właściciela), K10–K15. Pytanie: K0 (API Telegrama i CallMeBot sprawdzone z wiedzy).

Kroki usera: bot w `@BotFather`, w `backend/.env` serwera `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_NAME` i nowy `FIELD_ENCRYPTION_KEYS`; sprawdzenie łączności z VPS (README §7); deploy z nowym timerem `${SERVICE}-deliver`; aktywacja CallMeBot na własnym numerze i test z „Moje konto”.
