# Etap 11 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Ilustracje | `backend/scripts/landscapes.py` → `frontend/public/illustrations/*.svg` | krajobrazy generowane deterministycznie (warstwy wzgórz, góry, jezioro, las), kolory z palety |
| Tokeny i klasy | `frontend/src/styles/main.css` | cienie, promienie, `.card`, `.eyebrow`, tła sekcji |
| Komponenty | `frontend/src/components/PageHeader.vue`, `EmptyState.vue`, `PublicCard.vue`, `layouts/AppShell.vue` | nagłówek strony, pusty stan z ilustracją, ekrany bez sesji z panelem krajobrazu, nowy pasek boczny |
| Strona główna | `backend/config/templates/public/{base,home.pl,home.en}.html` | sekcje „portfolio” |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| L0 | Zakres z wiadomości usera 22.12.2026: modernizacja UI z krajobrazami i strona główna dla studentów, współlokatorów i właścicieli | U |
| L1 | Krajobrazy jako własne pliki SVG generowane skryptem (`landscapes.py`, ziarno stałe, kolory z palety i jej rozjaśnień), nie zdjęcia z sieci: agent nie ma narzędzia do pobierania plików (`curl` zablokowany), a licencje zdjęć trzeba by sprawdzić. Pliki statyczne (`/static/illustrations/`), więc te same w aplikacji i na stronach Django; nie reagują na kolor motywu użytkownika (dekoracja). Zdjęcia z licencją user może podmienić w tym katalogu. Aplikacja bierze ścieżkę z `lib/art.ts` (`art(scene)` = `BASE_URL` + `illustrations/…`): stały `src="/static/…"` albo `src="/illustrations/…"` w szablonie Vue psuł rozwiązywanie zasobów w Vite / vitest; szablony Django używają `{% static %}` | P |
| L2 | Pasek boczny w kolorze Forest (`#1B4332`) z jasnym tekstem, aktywna pozycja na Leaf Tint, pas lasu na dole; pasek górny biały. Treść jak dotąd (`max-w-6xl`) | P |
| L3 | `PageHeader` (tytuł `h1`, opis, akcje w slocie) na widokach list (media, zakupy, sprzątanie, serwis, raporty, ustawienia, powiadomienia, statystyki); widok okresu i pulpit zostają z własnymi nagłówkami (test E2E szuka `heading 12/2026`) | P |
| L4 | Ekrany bez sesji (logowanie, rejestracja, link, usunięcie konta): od `lg` dwie kolumny — panel z krajobrazem gór i trzema zaletami aplikacji, obok karta formularza; na telefonie pas krajobrazu nad kartą | P |
| L5 | `EmptyState` (mała ilustracja, tytuł, opis, opcjonalna akcja) w pustych listach | P |
| L6 | Strona główna: hero (dla kogo, nagłówek, podtytuł, przyciski, linia zalet, zrzut pulpitu na krajobrazie — `<picture>`: zrzut z telefonu poniżej 640 px), „Znasz to?” (3 problemy → rozwiązania), „Dla kogo” (3 karty), funkcje (6), „Jak to działa” (3 kroki), prywatność, FAQ (`<details>`, bez JS), pas CTA z krajobrazem; nawigacja do sekcji w nagłówku (od `md`). Osobna sekcja zrzutów odpadła: zrzut w hero wystarcza. Treść oceniona przez sub-agenta w roli właściciela produktu | P |
| L7 | Bez zmian zachowania i selektorów E2E (`link Media`, `li` pozycji okresu, `tbody tr`, nazwy dialogów) | P |

## Strona główna: ocena treści i układ (22.12.2026)

Treść PL / EN oceniał sub-agent `general-task-execution` w roli właściciela produktu i copywritera
(zgodność z funkcjami, ton, konkret). Przyjęte poprawki:

- nagłówek „Wspólne mieszkanie bez kłótni o rachunki, zakupy i sprzątanie” / „Flat-sharing without
  the arguments over bills, shopping and cleaning” (też `<title>` w `config/public.py`);
- podział mediów opisany zgodnie z kalkulatorem („po równo albo według wag pokoi, zawsze za dni
  pobytu”), opt-out jako „zwolnienie z opłaty”, para w jednym pokoju dzieli jego wagę;
- kod QR nie jest w powiadomieniu (czeka w aplikacji i w PDF); BLIK, wykres mediów, współlokator z
  Erasmusa; FAQ o przekazaniu mieszkania i o parze;
- tryb prywatny: pod przyciskiem „Do FlatFlow dołącza się z zaproszenia…” (bez obietnicy rejestracji).

Układ po obejrzeniu zrzutów (desktop 1280, telefon 390):

- hero: pas wzgórz `h-56 sm:h-64`, dolny odstęp treści `lg:pb-64`, żeby lista zalet nie leżała na
  wzgórzach; krótszy nadtytuł PL (jedna linia na desktopie);
- prywatność: trzy karty jedna pod drugą (ikona z lewej), nie trzy wąskie kolumny;
- pas końcowy: sekcja w kolorze Amber tint (`bg-warn-tint` = góra nieba `dawn.svg`, które trzyma ten
  kolor do połowy wysokości), ilustracja w przepływie pod treścią (`h-40`, od `sm` proporcjonalnie, do
  `max-h-72`), więc tekst nigdy nie wchodzi na wzgórza; ostatni grzbiet `dawn.svg` ma kolor Forest i
  przechodzi w stopkę. Strona główna wyłącza pas lasu nad stopką (`{% block footer_art %}` w
  `public/base.html`), bo jego przezroczyste niebo pokazywało jasne trójkąty między dwoma krajobrazami;
  polityka prywatności go zostawia.

Zrzuty pulpitu w hero (`frontend/public/landing/*.webp`) zrobione od nowa (`pytest -m landing e2e`)
po zmianie paska bocznego.

## Review (22.12.2026, `flatflow-review`): 8/10, bez blokerów

Poprawione (potwierdzone w kodzie):

- `AppShell.vue`: lista modułów w pasku bocznym przewija się (`min-h-0 overflow-y-auto`), więc
  „Wyloguj” zostaje na ekranie w niskim oknie; etykieta „Administracja” `text-white/70` (kontrast
  ≈ 6,3:1 zamiast ≈ 4,1:1).
- `loading="lazy"` na ilustracjach pod linią przewijania i w ukrytych kontenerach (pas lasu w stopce i
  w pasku bocznym, `dawn.svg`, panel gór i pas wzgórz w `PublicCard`, tło `PageHeader`);
  `fetchpriority="high"` na zrzucie pulpitu w hero. `e2e/test_screens.py` przed zrzutem przełącza
  leniwe obrazy na `eager` i czeka, aż się wczytają (zrzut całej strony nie przewija).
- `<title>` strony głównej ≤ 63 znaki z marką: „Rachunki, zakupy i sprzątanie we wspólnym
  mieszkaniu” / „Bills, shopping and cleaning for shared flats”; `h1` bez zmian.
- Treść: wyrównanie startowe zakupów opisane jako akcja („wyrównuje się jednym kliknięciem”), suma
  udziałów = „kwota rachunku” (nie faktury: kwota bywa z taryfy), EN „The person who handles the
  bills also decides…”, końcowe wezwanie w trybie prywatnym w trzeciej osobie („Osoba rozliczająca
  dodaje mieszkanie…”), bo zaproszony lokator nie zakłada mieszkania (`may_create_apartment`).
- Nagłówki: tytuł panelu `PublicCard` jako `<p>` (był `h2` przed `h1` widoku), `LoginView` i
  `MagicView` mają `h1` `sr-only` („Zaloguj się”).
- Akcje tylko dla właściciela w `PageHeader` jako `<template v-if="…" #default>` (Periods, Tariffs,
  Maintenance, Cleaning): mieszkaniec nie dostaje pustego kontenera akcji.
- `landscapes.py`: `max(0, …)` przy pierwszej jodle pasa lasu, zapis z `newline="\n"`; martwa klasa
  `group` na `<details>` usunięta.
- `test_public.py`: strona główna bez pasa lasu nad stopką, polityka prywatności z pasem.

Odrzucone: kontrast opisu `PageHeader` na tle wzgórz (pewność niska według samego review; wzgórza
mają krycie 35 % i maskę od lewej, na zrzutach `md` i desktop tekst czytelny) — do sprawdzenia
Lighthouse / axe razem z resztą (Q w podsumowaniu Etapu 9). Lokalizacja PL „Erasmus” vs EN „PLN i
polskie QR” to świadoma różnica, nie rozjazd.

## Podsumowanie etapu

Bramka na PostgreSQL po poprawkach review: ruff 0, format 0, mypy strict 0 (178 plików), pytest
269 passed, frontend (`pnpm check`: vue-tsc, eslint, vitest 68 passed, `api:check`; `pnpm build`)
OK, E2E 2 passed (Grudzień 2026, CSP); `scripts/predeploy_check.sh` OK. Zrzuty desktop / telefon
obejrzane, zrzuty pulpitu na stronę główną zrobione od nowa.

Uwaga o stabilności E2E: jeden przebieg `predeploy_check.sh` po poprawkach padł na limicie 5 s
(`Opublikowane` po publikacji okresu), a powtórka kroku `e2e` na limicie 30 s `networkidle` w
`test_csp.py`; procesor był wtedy zajęty w ≈ 85 % przez inne programy (inne projekty, edytory).
Kolejne dwa przebiegi (`e2e`, potem cały `predeploy_check.sh`) zielone. Kod publikacji i stron nie
był w tym etapie zmieniany; przy powtarzających się przypadkach warto podnieść domyślny limit asercji
(`expect.set_options(timeout=…)` z Playwrighta w `backend/e2e/conftest.py`; dziś domyślne 5 s).
