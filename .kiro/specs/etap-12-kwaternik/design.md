# Etap 12 — projekt i decyzje

Pomysł: aplikacja jest mieszkaniem, a każda sekcja jednym pokojem. Znak rozpoznawczy to ćwiartka
koła, czyli drzwi na rzucie mieszkania: jest w logo „K”, na krawędzi zdjęć i tabliczek z tekstem.

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Zdjęcia | `backend/scripts/room_photos.py` → `frontend/public/rooms/*.webp` | tabela `PHOTOS`: id w Pixabay, autor, wymiar, kadr; skrypt pobiera i przycina (wymaga `PIXABAY_API_KEY`), pliki są w repo |
| Marka | `backend/scripts/brand_images.py` → `frontend/public/` | ikony, `og-image.jpg`, `site.webmanifest`; te same kształty co `BrandMark.vue` i nagłówek `public/base.html` |
| Styl | `frontend/src/styles/main.css` | font, płaskie `.card`, `.card-strong`, narzędzia `quarter-bl` / `quarter-br` / `quarter-tr` |
| Komponenty | `PageHeader`, `ApartmentCover`, `CoverArt`, `EmptyState`, `PublicCard`, `AppShell`, `DashboardTile` | zdjęcie sekcji z `lib/rooms.ts` (`room(name)`) |
| Strona główna | `backend/config/templates/public/home.{pl,en}.html` | nowy układ, treść z Etapu 11 |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia.

| ID | Decyzja | Status |
|---|---|---|
| K1 | Nazwa „Kwaternik” w UI i w domenie `kwaternik.mikrus.dev`; nazwa kodowa FlatFlow zostaje w repo i na serwerze (`APP_NAME` ustawia ją w tytułach, logo, mailach i PDF; w treści strony głównej, manifeście i `auth.about` jest wpisana na stałe). Bez zmian: tytuł schematu OpenAPI, klucz `flatflow.language` w przeglądarce, nazwa bota Telegrama (ustala ją BotFather) | U / P |
| K2 | Sekcja = pokój: media i taryfy — lampa, zakupy — kuchnia, sprzątanie — łazienka, serwis — pralnia, raporty i statystyki — biurko, ustawienia — korytarz, powiadomienia — fotel. Okładki mieszkania: jasny salon, zielony salon, loft (wartości `theme_preset` w bazie bez zmian) | P |
| K3 | Zdjęcia z Pixabay (Content License: użycie w aplikacji bez opłat i bez wymogu podpisu; autorzy zapisani w `room_photos.py`), pobrane do repo, bo CSP blokuje obce adresy | U |
| K4 | Font Familjen Grotesk (`@fontsource-variable`, z własnej domeny). Wybrany z 12 sprawdzonych: ma polskie litery i cyfry równej szerokości (`tabular-nums`), których nie miał np. Albert Sans | P |
| K5 | Karty bez cienia, cień tylko dla elementów nad stroną (menu, okna). Jeden mocny element na pulpicie: kafel płatności w kolorze Forest (`.card-strong` podmienia tokeny dla dzieci) | P |
| K6 | Pasek boczny jasny (Surface), aktywna pozycja Forest; bez pasa lasu z Etapu 11 | P |
| K7 | Tekst nigdy nie leży na zdjęciu: nazwa mieszkania i końcowe wezwanie na stronie głównej stoją na tabliczce w kolorze tła, więc są czytelne na każdej okładce wgranej przez właściciela | P |
| K8 | Bez małych etykiet wersalikami nad nagłówkami (`.eyebrow` usunięta) i bez strzałek w linkach | P |
| K9 | W polskich mailach i w wiadomości Telegrama nazwa stoi po słowie „aplikacja” (`{{ app_name }}` nie da się odmienić) | P |

Zastępuje z Etapu 11: L1 (krajobrazy SVG, `landscapes.py`, `lib/art.ts`), L2 (ciemny pasek boczny),
wygląd L3–L6.

## Review (22.12.2026, `/review-ff`): 8/10, jeden bloker, poprawiony

- `room_photos.py` pobiera tylko z `https://…pixabay.com` (wcześniej bandit B310 zatrzymałby
  `scripts/audit.sh`);
- pasek górny na telefonie: przełącznik mieszkań zwęża się, a „Nowe mieszkanie” jest w menu „Więcej”
  (przycisk „+” chował się pod przyciskiem konta, błąd sprzed Etapu 12);
- `.card-strong`: jaśniejszy tekst pomocniczy, kontrast 4,5:1 także przy najjaśniejszych motywach;
- `.env.example` wygenerowany od nowa (brakowało kluczy Telegrama i `FIELD_ENCRYPTION_KEYS`).

Zostaje: bursztynowe etykiety (`text-warn` na `bg-warn-tint`) mają kontrast ok. 2,9:1, bo kolor Amber
`#D97706` ustala specyfikacja.

## Zmiana domeny (kroki usera)

1. Domena w panelu mikr.us na port 20264: gotowe (22.12.2026 adres odpowiada błędem 400 z Django, czyli
   ruch dochodzi). `flatflow.mikrus.dev` zostaw.
2. `backend/.env` na serwerze: `APP_NAME=Kwaternik`, `SITE_URL=https://kwaternik.mikrus.dev`,
   `DEFAULT_FROM_EMAIL=Kwaternik <…>` (ten sam adres co dotąd), a w `ALLOWED_HOSTS` i
   `CSRF_TRUSTED_ORIGINS` nowa domena obok starej.
3. Deploy (README, „Serwer (mikr.us)”) i `smoke_live`.

Po zmianie każdy loguje się od nowa (sesja jest przypisana do domeny), a linki logowania wysłane przed
zmianą działają dalej na starym adresie.
