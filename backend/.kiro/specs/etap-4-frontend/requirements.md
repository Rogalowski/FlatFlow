# Etap 4 — Frontend Vue 3 + Biophilic Light UI (PL/EN): wymagania

Źródło: `docs/FlatFlow_Specyfikacja.md` §2 (stack), §3 (role), §6 (dzwonek), §7 (endpointy), §8
(design system i 7 widoków), §10 (Etap 4); `DEPLOYMENT_OUTLINE.md` §1.3 (frontend budowany lokalnie,
django-vite); `scripts/predeploy_check.sh` (`pnpm check`).

DoD ze specyfikacji: spójny, dwujęzyczny interfejs PL/EN na desktop i mobile; pełny przepływ Owner
i Participant bez błędów vue-tsc i konsoli.

## R1. Fundament

- R1.1 Vite + Vue 3 (`<script setup lang="ts">`) + TypeScript strict + Pinia + Vue Router + vue-i18n
  + Tailwind + Lucide + Chart.js (vue-chartjs); pnpm z `packageManager`. Spec §2 wymienia PrimeVue /
  shadcn-vue: zamiast nich własne komponenty na natywnych elementach (decyzja F12).
- R1.2 Typy z OpenAPI backendu (`openapi-typescript`), regenerowane po każdej zmianie schematów.
- R1.3 `pnpm check` = vue-tsc + eslint + vitest; `pnpm build` → `frontend/dist` z manifestem.
- R1.4 Light Mode Design System (§8): tokeny kolorów, karty z ramką `#E2E8E5`, liczby
  `tabular-nums`; brak trybu ciemnego.
- R1.5 Zero polskich (ani angielskich) tekstów zahardkodowanych w komponentach: wszystko przez
  vue-i18n; błędy API tłumaczone po stabilnym `code`.
- R1.6 Mobile-first: desktop (nawigacja boczna) i telefon (dolny pasek nawigacji).

## R2. Pasek górny

- R2.1 Przełącznik mieszkań (mieszkania z `GET /api/auth/me/`), przełącznik języka [PL | EN]
  (zapis `preferred_language`), dzwonek z licznikiem nieprzeczytanych.
- R2.2 Dzwonek: lista powiadomień, oznaczanie przeczytanych, przejście do `action_url`; przy prośbie
  o zamianę sprzątania przyciski [Potwierdź] / [Odrzuć] (§6).

## R3. Widok 1 — logowanie (Magic Link)

- R3.1 Branding, przełącznik PL/EN, jedno pole e-mail → `request-link/`; komunikat „sprawdź pocztę”
  bez zdradzania, czy konto istnieje; obsługa limitu (rate limit).
- R3.2 `/auth/magic?token=...` → `verify-token/` (logowanie i zaproszenie), potem przekierowanie.
- R3.3 Link rejestracji i formularz `signup/` tylko gdy `allow_public_signup` z `GET /api/config/`.
- R3.4 Wylogowanie; odcięty dostęp (403 `access_revoked`) i wygasła sesja wracają do logowania.

## R4. Widok 2 — dashboard mieszkania

- R4.1 Karta okładkowa: własne zdjęcie albo 1 z 3 motywów SVG (Nowoczesny wieżowiec / Dom przy lesie
  / Loft).
- R4.2 4 kafelki „na teraz”: ostatnie media i saldo płatności, kolejka zakupów, bieżące i przyszłe
  sprzątanie, alerty serwisowe.

## R5. Widok 3 — media, najem, płatności, wykresy

- R5.1 Zakładki [Rozliczenia] | [Wykresy zużycia] | [Taryfy i liczniki (Owner)].
- R5.2 Rozliczenia: lista okresów (z podokresami), szczegóły okresu: data spisu, pozycje mediów,
  odczyty z podpowiedzią stanu „przed” i miękkim ostrzeżeniem o luce, przełącznik „Uwzględnij
  czynsz”, przeliczenie, publikacja, „Otwórz ponownie do korekty” (Owner); udziały lokatorów.
- R5.3 Panel płatności udziału: IBAN, BLIK, tytuł przelewu z „Kopiuj”, kod QR ZBP na pozostałą
  kwotę, lista wpłat częściowych z paskiem postępu, rejestrowanie i usuwanie wpłat (Owner),
  przycisk PDF (PL/EN).
- R5.4 Wykresy Chart.js: koszt i zużycie fizyczne (gaz m3, prąd kWh, woda m3) rok do roku.
- R5.5 Taryfy i liczniki (Owner): usługi, liczniki (dodanie, dezaktywacja), wersje taryf ze
  składnikami, klonowanie; Participant widzi aktywne stawki.

## R6. Widok 4 — zakupy domowe

- R6.1 Tabela zakupów roku, „+ Dodaj zakup”, edycja / usuwanie (własne; Owner wszystkie).
- R6.2 Pasek bilansu narastającego i wskaźnik kolejki; Owner: „Wyrównaj startowo” (w ustawieniach
  lokatora, R9) i „Zamknij rok i przenieś różnice”.

## R7. Widok 5 — kalendarz sprzątania

- R7.1 Widoki [Miesiąc] / [Tydzień] / [Lista]; bieżący tydzień podświetlony (Leaf Tint).
- R7.2 Owner: tygodnie (z opcją NIKT), przypisania całotygodniowe i dzienne (1 lub kilka osób),
  generator rotacji, katalog obowiązków.
- R7.3 Odhaczanie DONE (przypisani i Owner), „Zaproponuj zamianę”, odpowiedź na zamianę (także z
  dzwonka), wycofanie własnej prośby.

## R8. Widok 6 — serwis i przypomnienia

- R8.1 Pozycje serwisowe ze stanem (OK / zbliża się / po terminie), paskiem postępu do terminu,
  linkiem / telefonem serwisanta; „Wykonano dziś” (każdy członek); CRUD (Owner).

## R9. Widok 7 — ustawienia mieszkania (Owner)

- R9.1 Dane mieszkania: nazwa, adres, baner (zdjęcie lub motyw), dane do przelewu (IBAN, odbiorca,
  BLIK, szablon tytułu), termin płatności (+7 dni), tryb proporcji najmu.
- R9.2 Pokoje (metraż, waga, bazowy czynsz); lokatorzy: pobyty, indywidualny czynsz, zaproszenie,
  „Wyrównaj startowo zakupy”, „Podmień lokatora”, archiwizacja, „Odetnij dostęp po rozliczeniu”;
  wykluczenia z mediów (opt-out).
