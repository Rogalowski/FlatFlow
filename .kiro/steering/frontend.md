---
inclusion: auto
name: frontend
description: "FlatFlow Vue 3 frontend (frontend/src) - layout, API client and typed schemas (openapi-typescript), decimal amounts as strings, vue-i18n PL/EN and the no-bare-strings rule, own Ui* components on native elements (no UI library) + Tailwind design tokens, routes matching notification action_url, dev setup with django-vite, vitest tests. Use when reading, writing or reviewing frontend code or tests."
---

# Frontend (Vue 3, `frontend/`)

## Układ `frontend/src`

| Ścieżka | Zawartość |
|---|---|
| `main.ts`, `App.vue`, `session-end.ts` | pluginy (Pinia, i18n, router), `OverlayHost` (komunikaty, pytanie „na pewno?”), reakcja na utratę sesji; koniec sesji = przeładowanie strony logowania z powodem |
| `styles/public.css` | drugie wejście Vite: CSS stron publicznych, zwykły `<link>` także w dev (bez mrugnięcia bez stylów) (tokeny + `@source` szablonów `backend/config/templates/public/`); strony renderuje Django, bez JS aplikacji |
| `api/client.ts` | `api` (openapi-fetch), `call()` → dane albo `ApiFailure {status, code}`; CSRF z ciasteczka `csrftoken`; 401 / 403 `access_revoked` → `handleSignedOut`; `nextCursor(next)` (parametr `cursor` stron kursorowych) |
| `api/openapi.json`, `api/schema.d.ts` | schemat z `manage.py export_openapi` i typy z `pnpm api:types` — **nie edytuj ręcznie** |
| `router.ts`, `navigation.ts` | trasy (zgodne z `action_url` powiadomień; `meta.title` = klucz i18n tytułu karty, `setTitle` po każdej nawigacji i zmianie języka), sekcje paska bocznego / dolnego |
| `stores/` | `session` (config, `me`, bieżące mieszkanie, rola), `apartment` (dane mieszkania), `notifications` (dzwonek, zamiany), `overlays` (komunikaty i pytanie „na pewno?”) |
| `layouts/AppShell.vue` | pasek górny (mieszkania, imię, język, dzwonek), nawigacja desktop (≥ lg: jasny pasek boczny, aktywna pozycja w kolorze Brand, na dole „Kontakt” i przełącznik motywu) / telefon (dolny pasek + „Więcej”: pozostałe działy jako `SectionTab`, pod linią reszta opcji) |
| `views/` | widoki §8: `LoginView`, `MagicView`, `GoogleView` (`/auth/google`, powrót z Google i imię do nowego konta), `SignupView`, `InstallView` (`/install`), `DashboardView`, `billing/`, `ExpensesView`, `cleaning/`, `MaintenanceView`, `waste/` (terminy wywozu śmieci, import `.ics`), `settings/` (też `TransferPanel` — przekazanie mieszkania), `NotificationsView` (`/notifications`, wszystkie powiadomienia), `DeleteAccountView` (`/auth/delete`, link z maila potwierdzający usunięcie konta), `ReportsView` (`/apartments/:id/reports`, raport PDF; `?year=&month=` z linku w powiadomieniu), `UsageView` (`/user-stats`, statystyki użytkowania, `meta.superuser`) |
| `components/ui/` | własne komponenty na natywnych elementach (bez biblioteki UI, F12): `UiButton` (`variant` primary / outline / ghost / danger, `size`, `icon`, `loading`), `UiDialog` (`<dialog>`, `side` = panel boczny), `UiDropdown` (`sheet`: na telefonie na szerokość ekranu), `UiMenu` (pozycje z `icon` i `current`, slot `before` nad listą), `UiSelect` (`<select>`, opcje `{ value, label }`), `UiSegmented`, `UiCheckList`, `UiNumber`, `UiAlert`, `UiSkeleton` |
| `components/` | wspólne: `GoogleButton` („Kontynuuj z Google”, gdy serwer ma klucze; kolory `google*` i logo według zasad Google), `TurnstileCheck` (Cloudflare w formularzu rejestracji, gdy serwer ma klucze), `SentMail` (po wysłaniu maila: pole na kod, powrót do okna po otwarciu linku), `InstallPanel` (instalacja na telefonie i komputerze: `/install` i menu), `AppCredits` (stopka: Mikrus i autor), `PageHeader` (nagłówek widoku listy: `title`, `description`, `photo` = pokój sekcji, akcje w slocie), `EmptyState` (pusta lista: zdjęcie, `title`, `hint`, akcja w slocie), `PublicCard` (ekrany bez sesji: od `lg` zdjęcie i zalety obok formularza), `BrandMark` (Mieszko: dwa domki z oknami, koroną i wąsami; lewy domek w kolorze `mark`; `compact`: na telefonie sam znak), `SectionIcon` (ikona sekcji na kaflu w jej kolorze), `SectionTab` (sekcja w dolnym pasku i w „Więcej”), `LanguageSwitch` (`compact`: na telefonie przycisk z listą), `DashboardTile` + `TileArt` (kolorowy kafel pulpitu z rysunkiem), `ContactPanel` (wiadomość do operatora: w menu i w „Moje konto”; w demo sam adres), `RolesPanel` (moja rola w każdym mieszkaniu, „Moje konto”), `CostBars` (słupki kosztów, CSS), `PersonInitial`, `DecimalInput`, `CopyField`, `StatusTag`, `CoverArt`, `NotificationBell` + `NotificationItem`, `OverlayHost`, `AuditPanel` (rozwijana historia zmian modułu / pozycji), `LoadMore` (koniec listy stron: `IntersectionObserver` + przycisk), `ChannelsPanel` (kanały powiadomień: e-mail, Telegram, WhatsApp), `DeleteAccountPanel`, `ApartmentSwitcher` (przełącznik mieszkań w pasku górnym: karty z `/api/apartments/overview/`, ładowane przy otwarciu)… |
| `lib/` | `format.ts` (kwoty, daty, `ago()` — czas względny), `decimal.ts` (porównania i sumy stringów), `dates.ts` (`weekOf(data, pierwszy dzień)`), `install.ts` (`canInstall`, `install()`, `isInstalledApp`; `beforeinstallprompt` łapie `main.ts`), `pending-login.ts` (prośba o kod czeka 15 min w `localStorage`), `stored-theme.ts` (wybrany motyw w `localStorage`, bez Vue: wspólny z publicznymi stronami, `public.ts`), `theme.ts` (`isDark`, `setDark` — motyw tego urządzenia; `textOn` — czarny albo biały tekst na kolorze osoby; motyw z koloru użytkownika), `chart.ts` (kolory Chart.js dla obu motywów, widok daje `:key="chartKey"`), `feedback.ts` (`useFeedback`: komunikaty, tłumaczenie błędów), `confirm.ts` (`useConfirm().require({ message, accept })`), `useLoad.ts`, `usePages.ts` (strony kursorowe: `more()`, `reset()`), `usage.ts` (statystyki: odsłony tras i kliknięcia nazwane kluczem i18n etykiety albo `link:<trasa>`, partie co 15 s; wyłączone w testach), `visits.ts` (odwiedziny stron bez logowania w Umami: sama ścieżka, przez API; strony Django ładują ją z `src/public.ts`), `waste.ts` (frakcje, kolory pojemników, daty „co N tygodni”), `ics.ts` (plik `.ics` → daty według nazw wydarzeń; `ical.js` ładowany dopiero tu), `rooms.ts` (`room(name)`: adres zdjęcia pokoju z `BASE_URL`; nie wpisuj `/static/…` ani `/rooms/…` wprost w `src`, bo Vite i vitest próbują je rozwiązać jako moduły) |
| `i18n/pl.json`, `i18n/en.json`, `i18n/calendar.ts` | teksty UI i kody błędów API; nazwy miesięcy i dni (`weekdaysFrom`: tydzień od wybranego dnia) |
| `styles/main.css` | tokeny Tailwind nazwane rolą (`bg-canvas`, `text-brand`, `border-line`, `ok-tint`…, kolory sekcji `tone-*` i kafli `tile-*`), ich wartości dla ciemnego motywu, font Figtree, 17 px, cienie `shadow-soft`, `shadow-lift` tylko dla elementów nad stroną, narzędzia `quarter-bl` / `quarter-br` / `quarter-tr` (jeden róg jako ćwiartka koła, bez innych zaokrągleń na tym elemencie) i klasy `.card`, `.card-strong` (najważniejsza karta widoku, ciemna), `.card-fill` (z `bg-tile-*`: karta w kolorze sekcji), `.field` (pola i `<select>`), `.check` |

## Zasady

- `<script setup lang="ts">`, Composition API, importy jawne (bez auto-importów).
- **Kwoty i liczby z API zostają stringami** (`"459.89"`): wyświetlanie `money()` / `rate()` /
  `quantity()` z `lib/format.ts` (Intl na stringu), porównania i sumy `lib/decimal.ts`, pola
  formularzy `DecimalInput` (wysyła string). `Number()` tylko do szerokości paska postępu i do
  Chart.js (rysowanie). Sumy domenowe liczy backend.
- **Zero tekstów w szablonach**: ESLint `vue/no-bare-strings-in-template` (dozwolona interpunkcja).
  Klucze w `pl.json` i `en.json` muszą być identyczne, a każdy klucz z `t('…')` w kodzie musi istnieć (`i18n.spec.ts`). Błąd API: `errorMessage(e)`
  → `errors.<code>`; nowy kod błędu w backendzie = wpis w obu plikach (`config/tests/test_frontend.py`).
- Daty `DD.MM.RRRR` w obu językach (`day()`), wysyłane jako `YYYY-MM-DD`.
- Bez bibliotek komponentów: pola to natywne `<input class="field">` / `<textarea class="field">`, reszta z `components/ui/`. Nowy element UI najpierw z natywnego HTML.
- Paleta to jedna rodzina w OKLCH: kafle sekcji mają zbliżoną jasność i umiarkowane nasycenie, a odcień jedno znaczenie
  (śliwka = aplikacja: linki i zaznaczenie, czerwień = problem, więc żadna sekcja nie jest różowa ani czerwona).
  20 kolorów osób (`apps/accounts/colors.py`) ma co najmniej 3:1 na jasnej i ciemnej karcie; ich zmiana wymaga
  migracji danych (wzór: `accounts/0009`). Kontrasty pilnuje `lib/theme.spec.ts`.
- Kolory tylko z tokenów (`styles/main.css`), bez `white`, `black` i kodów hex w komponentach: każdy widok
  działa w jasnym i ciemnym motywie. Zieleń „zrobione / opłacone” to `ok`, nie `accent`. Liczby w tabelach
  `tabular-nums` (klasa `num` albo `<table>`).
- CSP (Etap 9, `SECURE_CSP`): skrypty i style tylko z własnej domeny albo z nonce odpowiedzi.
  Bez atrybutów `style="…"`, inline `<script>` / `<style>`, `on…=` i `v-html` w szablonach (CSP je
  blokuje); dynamiczne style przez `:style` albo klasy (Vue i Chart.js piszą przez CSSOM, co CSP
  przepuszcza). Bez zasobów z obcych domen (`img-src 'self' data:`); wyjątki, gdy są klucze: żądanie do
  `gateway.umami.is` (`visits.ts`) i ramka Cloudflare (`TurnstileCheck`). Obcego skryptu statystyk nie wklejaj.
  Pilnuje tego `backend/e2e/test_csp.py`.
- Uprawnienia w UI to tylko wygoda: decyduje backend (403 / 404). Ustawienia: `session.isOwner`; edycja części: `session.canManage('BILLING')` itd.; włączone części i rodzaj mieszkania też z sesji. Nie
  pokazuj akcji, które backend zawsze odrzuci dla danego stanu (status pobytu, rola, szkic okresu).
- PATCH: pomijaj pola, których nie zmieniasz; `null` tylko dla pól z `NULLABLE` w schemacie backendu.
  Uwaga na pola, gdzie pominięcie ≠ `null` (np. `monthly_rent` pobytu: pominięte = czynsz pokoju).
- Ładowanie danych: `useLoad` (bierze tylko najnowszą odpowiedź); mieszkanie w sesji zmienia się
  w `router.afterEach`, więc opuszczany widok nie ładuje danych z nowym mieszkaniem.
- Liczebniki: `t(klucz, n)` z formami `jeden | wiele` (`{n}` w tekście).
- Po zmianie schematów API: `manage.py export_openapi` (cwd `backend`) → `pnpm api:types` → `pnpm check`.

## Dev

- Dwa procesy (uruchamia user): `manage.py runserver` (40088) i `pnpm dev` (Vite 40089, HMR).
  Strona zawsze z http://localhost:40088 (django-vite, `DEBUG=True` → skrypty z Vite), więc sesja,
  CSRF i linki Magic Link działają bez proxy.
- `pnpm build` → `frontend/dist` + `.vite/manifest.json` (django-vite czyta go przy `DEBUG=False`).
  Na serwerze `collectstatic` kopiuje `dist` (`STATICFILES_DIRS`) do `backend/staticfiles`, a
  serwuje go WhiteNoise; test E2E (`backend/e2e/`) klika po tym buildzie.
- Logowanie w dev: z `DEBUG=True` i lokalnym `SITE_URL` `request-link/` zwraca 200 `{link}`, a
  `LoginView` pokazuje link pod komunikatem (`MAGIC_LINK_IN_RESPONSE`; na serwerze
  `check --deploy` go odrzuca, E006).
- `pnpm build` najpierw usuwa `dist` (`fs.promises.rm`): `emptyOutDir` Vite nie czyści katalogu w
  ścieżce z półpauzą (Node 24.1 `fs.rmSync`), a `dist` idzie na serwer w całości.

## Testy (`pnpm check` = vue-tsc + eslint + vitest + `api:check`)

- `*.spec.ts` obok kodu; `src/test/setup.ts` podmienia `fetch` (mapa `answers`, lista `requests`,
  `Reply(status, body)`), `src/test/mount.ts` montuje z pluginami (`mountApp`, `freshPinia`, `settle`),
  `src/test/fixtures.ts` (`ME`, `signIn(pinia, owner)`). jsdom nie ma `IntersectionObserver`: spec
  podstawia go `vi.stubGlobal`.
- Testuj logikę (formatowanie, decimal, daty, klient API) i kluczowe zachowania komponentów; pełne
  przepływy E2E w Etapie 5.
