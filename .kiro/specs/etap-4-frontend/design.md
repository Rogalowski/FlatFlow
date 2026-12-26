# Etap 4 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Powłoka SPA | `backend/config/` (`views.spa`, `templates/index.html`), django-vite | Django serwuje `index.html` pod każdą ścieżką poza `api/`, `admin/`, `static/`, `media/`; skrypty z serwera Vite (dev) albo z manifestu `frontend/dist` (build) |
| Schemat API | `manage.py export_openapi` → `frontend/src/api/openapi.json` → `pnpm api:types` → `src/api/schema.d.ts` | jedno źródło typów; test backendu pilnuje aktualności pliku |
| Klient API | `frontend/src/api/client.ts` (openapi-fetch) | ciasteczko sesji, nagłówek `X-CSRFToken`, błędy `{code, detail}` |
| Stan | Pinia: `session` (config, `me`, bieżące mieszkanie), `notifications` | reszta danych lokalnie w widokach |
| Widoki | `frontend/src/views/` | 7 widoków §8 + logowanie / magic link / rejestracja |
| Tłumaczenia | `frontend/src/i18n/{pl,en}.json` | UI i kody błędów API; test parytetu kluczy |

## Trasy SPA

Zgodne z `action_url` powiadomień backendu.

| Ścieżka | Widok |
|---|---|
| `/login`, `/signup`, `/auth/magic?token=` | logowanie, rejestracja (gdy `allow_public_signup`), wejście z linku |
| `/` | przekierowanie do pierwszego mieszkania (albo ekran „brak mieszkania”) |
| `/apartments/:id` | dashboard |
| `/apartments/:id/billing` (+ `/:periodId`), `/billing/charts`, `/billing/tariffs` | media: rozliczenia, wykresy, taryfy i liczniki |
| `/apartments/:id/expenses`, `/cleaning`, `/maintenance`, `/settings` | zakupy, sprzątanie, serwis, ustawienia (Owner) |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| # | Decyzja | Status |
|---|---|---|
| F1 | Serwowanie: django-vite 3.2 już w Etapie 4 (`DEPLOYMENT_OUTLINE.md` planował go na deploy). Dev: dwa procesy — `manage.py runserver` (40088) i `pnpm dev` (Vite 40089, HMR); otwierasz http://localhost:40088, więc sesja, CSRF i linki Magic Link (`SITE_URL`) działają bez zmian w `.env`. Build: manifest z `frontend/dist/.vite/manifest.json`; WhiteNoise dochodzi w Etapie 5. `dev_mode = DEBUG` | P |
| F2 | Wersje: Vue 3.5, Vue Router 5, Pinia 4, vue-i18n 11, Tailwind 4 (`@tailwindcss/vite`), `@lucide/vue` 1 (`lucide-vue-next` jest wycofany), Chart.js 4 + vue-chartjs 5, openapi-typescript 7 + openapi-fetch 0.17, Vite 8, Vitest 5 + jsdom + @vue/test-utils, ESLint 10 (eslint-plugin-vue, @vue/eslint-config-typescript). Bez biblioteki komponentów (F12). TypeScript 5.9, nie 7: typescript-eslint wymaga < 6.1, openapi-typescript `^5`. Node 24 (lokalnie 24.1.0, `@types/node` 24), pnpm 10.34 (`packageManager`, ta sama wersja główna co zainstalowana 10.22) | P |
| F3 | Wygląd: tokeny palety ze specyfikacji w `styles/main.css` (`@theme` Tailwinda: `bg-canvas`, `text-forest`, `border-line`, `warn-tint`…), klasy `.card`, `.field`, `.check`; tylko Light Mode (`color-scheme: light`). Ikony Lucide | P |
| F4 | Kwoty w przeglądarce zostają stringami z API: wyświetlanie `Intl.NumberFormat(..., {style: "currency"})` wywołane na stringu (dokładny zapis dziesiętny), pola formularzy wysyłają stringi, sumy liczy backend. Jedyny ułamek binarny to szerokość paska postępu wpłaty / terminu serwisu (tylko wygląd) | P |
| F5 | Język: zalogowany — `preferred_language` (przełącznik zapisuje `PATCH /api/auth/me/`); przed logowaniem — wybór zapamiętany w `localStorage`, domyślnie PL. Daty `dd.mm.rrrr` w obu językach (jak w mailach i PDF) | P |
| F6 | Nawigacja: desktop (≥ 1024 px) pasek boczny; telefon — dolny pasek: Pulpit, Media, Zakupy, Sprzątanie, Więcej (Serwis, Ustawienia) | P |
| F7 | Motywy okładki: 3 własne ilustracje SVG w palecie marki (`MODERN_TOWER`, `FOREST_HOUSE`, `LOFT`); zdjęcie `cover_image` ma pierwszeństwo | P |
| F8 | Dzwonek: licznik z `me` odświeżany co 60 s i przy powrocie do karty (bez WebSocketów, spec: lekko, bez Redisa); prośba o zamianę ma w panelu [Potwierdź] / [Odrzuć] | P |
| F9 | Nowe mieszkanie: w przełączniku mieszkań „+ Nowe mieszkanie” dla staff i istniejących właścicieli (D12/D13 Etapu 1) | P |
| F10 | Testy frontendu (Vitest): logika (formatowanie kwot i dat, mapowanie błędów, tygodnie kalendarza), parytet kluczy PL/EN, kilka testów komponentów; przepływy E2E w Etapie 5 | P |
| F11 | PDF: przycisk z wyborem PL/EN otwiera `GET /api/shares/{id}/export-pdf/?lang=`; QR: `<img>` z `payment-qr/` | P |
| F12 | **Bez PrimeVue** (decyzja usera 19.12.2026: niezależność; PrimeVue 5 wymaga klucza licencji PrimeUI, 4.5 nie dostaje poprawek). Własne komponenty Vue 3 w `src/components/ui/` na natywnych elementach przeglądarki (`code-style.md`: natywne API przed bibliotekami): `UiButton`, `UiDialog` (`<dialog>` z `showModal()`, też panel boczny), `UiDropdown` / `UiMenu`, `UiSelect` (`<select>`), `UiSegmented`, `UiCheckList` (pola wyboru zamiast multiselectu), `UiNumber`, `UiAlert`, `UiSkeleton`; komunikaty i pytanie „na pewno?” w `stores/overlays.ts` + `OverlayHost.vue` (`useFeedback`, `useConfirm`). Specyfikacja §2 wymienia PrimeVue / shadcn-vue — odstępstwo uzgodnione | U |
| F13 | Komunikaty o błędach: każdy kod `ApiError` z backendu ma tłumaczenie w `errors.*` obu plików (test `config/tests/test_frontend.py`); brak tłumaczenia → komunikat ogólny | P |
| F14 | `manage.py export_openapi` zapisuje schemat do `frontend/src/api/openapi.json` (w repo), test backendu pilnuje aktualności; tytuł API stały „FlatFlow API” (nie `APP_NAME`), żeby schemat nie zależał od `.env` | P |
| F15 | Uprawnienia w UI odzwierciedlają backend, ale go nie zastępują: Owner widzi edycję, Participant podgląd. Zakładka „Taryfy i liczniki” jest dla wszystkich (spec §3: lokator widzi aktywne stawki — tylko obowiązujące dziś, bez szablonów); „Ustawienia” tylko Owner (trasa `meta.owner`) | P |
| F16 | Pola kwot i odczytów (`DecimalInput`) przyjmują przecinek lub kropkę i wysyłają string z kropką; VAT wpisywany w procentach (23), zamieniany na ułamek (0.23) przesunięciem przecinka na stringu | P |
| F17 | Prośby o zamianę: dzwonek z [Potwierdź] / [Odrzuć] dla adresata oczekującej prośby; dodatkowo pasek „Prośby o zamianę” nad kalendarzem (adresat decyduje, autor może wycofać) | P |
| F18 | Utrata sesji (401) albo odcięty dostęp (403 `access_revoked`) w dowolnym żądaniu poza `/me` → powrót do logowania z komunikatem; przy odcięciu jednego mieszkania i dostępie do innego → na pulpit | P |
| F19 | Bramka (skill `backend-gate`) ma krok `frontend` (`pnpm check && pnpm build`); `scripts/setup_dev.sh` i `predeploy_check.sh` (wzorzec Imponderium, `.env.pytest`) zostają do dopasowania w Etapie 5 | P |
| F20 | Pola dat: natywne `type="date"` (kalendarz i format pola w języku przeglądarki, wysyłają `YYYY-MM-DD`; wyświetlanie w aplikacji zawsze `DD.MM.RRRR`). Miesiąc okresu: dwa pola wyboru (miesiąc, rok), bo `type="month"` nie działa w Firefoksie na komputerze | P |
| F21 | Wymagane przeglądarki: z `Intl.NumberFormat` v3 (formatowanie kwoty prosto ze stringa): Chrome / Edge 106+, Safari 15.4+, Firefox 116+ | P |
| F22 | Koniec sesji (wylogowanie, wygasła sesja, odcięty dostęp bez innego mieszkania) przeładowuje stronę logowania (`session-end.ts`), więc w pamięci nie zostają dane poprzedniego użytkownika; komunikat zależy od powodu (`?reason=expired\|revoked`) | P |
| F23 | Powłoka SPA nie przejmuje ścieżek `/api`, `/admin`, `/static`, `/media` (także bez ukośnika) ani plików w korzeniu (`favicon.ico`, `robots.txt` → 404); `<html lang>` z języka zalogowanego, ikona strony wbudowana (data URI) | P |

## Review Etapu 4 (flatflow-review, 7/10)

Poprawione:

- **Czynsz nowego lokatora** (bloker): puste pole wysyłało `monthly_rent: null` (= brak czynszu), a
  backend przy pominiętym polu bierze czynsz pokoju. Teraz pole jest pomijane, podpowiedź pokazuje
  czynsz pokoju; w edycji pustka = brak czynszu. Test treści żądania.
- Akcje kończące się zawsze 4xx: edycja zakupu po `created_by_id` (jak backend), akcje pobytów
  według statusu i roli (osobna grupa „Wprowadzą się”), usuwanie wpłaty tylko w opublikowanym
  okresie, „Zamknij rok” po końcu roku (G21 w `etap-16`), wyczyszczenie taryfy w edycji pozycji, puste pola liczb.
- Wyścigi: `useLoad` i store mieszkania biorą tylko najnowszą odpowiedź (brak danych przelewu innego
  mieszkania); mieszkanie w sesji zmienia się po zakończeniu nawigacji (`afterEach`), a URL cudzego
  mieszkania nie ładuje go; dialogi czyszczą dane przed wczytaniem; błąd `/api/config/` nie zostawia
  pustej strony.
- QR po wpłacie: nowy adres obrazka (`?v=<pozostało>`), więc przeglądarka pobiera kod z nową kwotą.
- `verify-token` z 403 `access_revoked`: komunikat „Dostęp odcięty” zamiast „Sesja wygasła”
  (`sessionWatch` pomija `/api/auth/*`); koniec sesji przeładowuje stronę (F22).
- Suma wag z 4 miejscami (0,9999 nie wygląda jak 1); domyślny opt-out Internetu przy nowym medium;
  kopiowanie do schowka z obsługą błędu; liczebniki („1 dzień” / „5 dni”, „1 day”); bez sztywnych
  „15 minut” / „24 h” (czasy z konfiguracji serwera); tokeny `warn-tint` / `alert-tint` zamiast
  kolorów domyślnych Tailwinda; ESLint sprawdza też `label` / `header` / `placeholder`; unikalne id
  gradientu okładki; potwierdzenie usunięcia obowiązku; data „wykonano dziś” z serwera; wiersze
  udziałów z klawiatury; dzwonek ładuje listę przy otwarciu; powłoka SPA (F23).

Odrzucone / przesunięte:

- Kontrast `#D97706` drobnym tekstem (~3:1): kolor ostrzeżenia jest zadany specyfikacją (§8);
  tła statusów przeszły na tokeny. Do ewentualnej korekty palety z userem.
- Filtr taryf „obowiązujące dziś” dla lokatora jest tylko widokiem: API pokazuje członkom wszystkie
  wersje (spec: pełna przejrzystość stawek).
- Nie da się wrócić do automatycznej nazwy okresu po jej zmianie (drobne; nazwa jest edytowalna).
- `normalize` nie obsługuje zapisu wykładniczego (`0E-7`): backend przy obecnych skalach (≤ 6 miejsc)
  go nie wysyła.
- Ostrzeżenie Vite o paczce `main` > 500 kB: zniknęło po usunięciu PrimeVue (`main` 219 kB).

## Przepisanie bez PrimeVue (F12, review flatflow-review 6/10)

Wszystkie widoki przeszły na `components/ui/` (natywne `<dialog>`, `<select>`, `<input>`), paczki
`primevue`, `@primeuix/themes`, `tailwindcss-primeui` usunięte; główny plik JS 586 kB → 219 kB.

Poprawione po review:

- Komunikaty (toasty) były pod otwartym oknem: modalny `<dialog>` jest w top layer, a reszta strony
  `inert`. Teraz `stores/overlays.ts` zna otwarte okna, a `OverlayHost` przenosi komunikaty do
  najwyższego (test).
- Okno zamykało się przy kliknięciu w pusty obszar panelu bocznego albo po zaznaczeniu tekstu z
  puszczeniem myszy poza oknem: zamyka tylko naciśnięcie i puszczenie na tle, poza prostokątem okna.
- Zagnieżdżone `<label>` przy liście osób (klik w „Kto” przełączał pierwszą osobę) → `fieldset`.
- `UiDropdown` zdejmuje nasłuchy także przy odmontowaniu i oddaje fokus przyciskowi; menu to zwykła
  lista przycisków (bez `role="menu"` bez strzałek).
- Katalog obowiązków: po odmowie serwera pole wraca do zapisanej wartości.
- Pola 16 px na telefonie (iOS nie powiększa strony), strona nie przewija się pod oknem, formularz
  wpłaty układa się według szerokości panelu (`@container`), fokus w „na pewno?” na „Nie”, etykiety
  pól wykluczeń, nazwy grup przełączników, porządki w klasach.

Odrzucone:

- Odcienie `#74B091` / `#A3CDB7` w wykresie i ilustracjach okładek: kolory serii i grafik, nie
  elementów UI (paleta §8 opisuje role interfejsu).
