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
| `api/client.ts` | `api` (openapi-fetch), `call()` → dane albo `ApiFailure {status, code}`; CSRF z ciasteczka `csrftoken`; 401 / 403 `access_revoked` → `handleSignedOut` |
| `api/openapi.json`, `api/schema.d.ts` | schemat z `manage.py export_openapi` i typy z `pnpm api:types` — **nie edytuj ręcznie** |
| `router.ts`, `navigation.ts` | trasy (zgodne z `action_url` powiadomień), sekcje paska bocznego / dolnego |
| `stores/` | `session` (config, `me`, bieżące mieszkanie, rola), `apartment` (dane mieszkania), `notifications` (dzwonek, zamiany), `overlays` (komunikaty i pytanie „na pewno?”) |
| `layouts/AppShell.vue` | pasek górny (mieszkania, PL/EN, dzwonek), nawigacja desktop (≥ lg) / telefon (dolny pasek + „Więcej”) |
| `views/` | widoki §8: `LoginView`, `MagicView`, `SignupView`, `DashboardView`, `billing/`, `ExpensesView`, `cleaning/`, `MaintenanceView`, `settings/` |
| `components/ui/` | własne komponenty na natywnych elementach (bez biblioteki UI, F12): `UiButton` (`variant` primary / outline / ghost / danger, `size`, `icon`, `loading`), `UiDialog` (`<dialog>`, `side` = panel boczny), `UiDropdown`, `UiMenu`, `UiSelect` (`<select>`, opcje `{ value, label }`), `UiSegmented`, `UiCheckList`, `UiNumber`, `UiAlert`, `UiSkeleton` |
| `components/` | wspólne: `DecimalInput`, `CopyField`, `StatusTag`, `CoverArt`, `NotificationBell`, `OverlayHost`… |
| `lib/` | `format.ts` (kwoty, daty), `decimal.ts` (porównania i sumy stringów), `dates.ts` (tygodnie pon–nd), `feedback.ts` (`useFeedback`: komunikaty, tłumaczenie błędów), `confirm.ts` (`useConfirm().require({ message, accept })`), `useLoad.ts` |
| `i18n/pl.json`, `i18n/en.json`, `i18n/calendar.ts` | teksty UI i kody błędów API; nazwy miesięcy i dni (tydzień od poniedziałku) |
| `styles/main.css` | tokeny Tailwind (`bg-canvas`, `text-forest`, `border-line`, `warn-tint`…) i klasy `.card`, `.field` (pola i `<select>`), `.check` |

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
- Kolory tylko z tokenów (`styles/main.css`); tylko Light Mode; liczby w tabelach
  `tabular-nums` (klasa `num` albo `<table>`).
- Uprawnienia w UI to tylko wygoda: decyduje backend (403 / 404). Owner: `session.isOwner`. Nie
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
  `Reply(status, body)`), `src/test/mount.ts` montuje z pluginami (`mountApp`, `freshPinia`, `settle`).
- Testuj logikę (formatowanie, decimal, daty, klient API) i kluczowe zachowania komponentów; pełne
  przepływy E2E w Etapie 5.
