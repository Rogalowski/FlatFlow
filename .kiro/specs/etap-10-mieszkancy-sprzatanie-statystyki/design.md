# Etap 10 — projekt i decyzje

## Architektura

| Część | Gdzie | Co |
|---|---|---|
| Przeszkoda usunięcia konta | `apps/accounts/deletion.py` (`blockers`) | `account_has_unpaid_shares` |
| Ciasteczko sesji | `config/settings.py` | `__Host-sessionid` przy `SITE_URL` https |
| Mieszkańcy | `apps/apartments/{schemas,services,api}.py`, `frontend/src/views/settings/TenanciesPanel.vue` | historia, dane kontaktowe, `remove/` |
| Sprzątanie | `apps/cleaning/{models,services,api,schemas}.py` (migracja `0002`), szablony `notifications/swap_*`, `activity.*`, `frontend/src/views/cleaning/` | rezerwacje, zamiany od razu z cofnięciem, prośba właściciela z uwagą |
| Statystyki | nowa aplikacja `apps/usage` (`UsageEvent`, API `/api/usage/`), `frontend/src/lib/usage.ts`, `views/UsageView.vue` (`/user-stats`) | odsłony i kliknięcia, zakładka superusera |

## Decyzje i założenia

Status: **U** uzgodnione, **P** do potwierdzenia, **Q** pytanie.

| ID | Decyzja | Status |
|---|---|---|
| H0 | Odpowiedzi usera na pytania Q (22.12.2026): MFA niepotrzebne (S11); limitów nie ustawiać (S13 — pierwsze zaproszenie bez limitu; nowe akcje Etapu 10 bez limitów); właściciel może usunąć osobę z mieszkania (S9 akceptowane, akcja H8); reszta według rekomendacji agenta: K0 (API Telegrama i CallMeBot) i W19 (`NUM_PROXIES`) sprawdza user na serwerze, B12 / B14 (listy OWASP, treść polityki) weryfikuje user, S1 akceptowane w trybie prywatnym — do poprawy przed `ALLOW_PUBLIC_SIGNUP=True`, S17 → H3, niezapłacone udziały → H2 | U |
| H1 | Nowe pozycje planu: Etap 10 (ten) = funkcje: mieszkańcy, sprzątanie, statystyki, rekomendacje bezpieczeństwa; Etap 11 = modernizacja UI z ilustracjami krajobrazów i strona główna „portfolio” (studenci, współlokatorzy, właściciele). Najpierw funkcje, żeby nowy wygląd objął też nowe ekrany | P |
| H2 | Przeszkoda `account_has_unpaid_shares`: udziały `UNPAID` / `PARTIAL` w okresach `PUBLISHED` (także z zakończonych pobytów), z nazwami mieszkań. Powód: roszczenie właściciela (RODO art. 17 ust. 3 lit. e); po wpłacie (albo korekcie właściciela) konto można usunąć | P |
| H3 | `SESSION_COOKIE_NAME = "__Host-sessionid"`, gdy `SITE_URL` jest https (serwer): ciasteczka z sąsiednich subdomen `mikrus.dev` nie podmienią sesji. Lokalnie i w testach `sessionid`. Ciasteczko CSRF zostaje `csrftoken` (czyta je SPA; Django i tak sprawdza `Origin`). Pierwszy deploy wyloguje wszystkich raz | P |
| H4 | Zamiana: prośba od razu zmienia grafik (`applied_at`), adresat potwierdza (`ACCEPTED`, bez zmian) albo odrzuca (`REJECTED`); proszący może wycofać (`CANCELLED`, adresat dostaje to też e-mailem). Przekazać można tylko dyżur nieodhaczony (409 `duty_closed`). Odrzucenie i wycofanie przywracają poprzedni stan, jeśli dyżury są nadal takie, jak zostawiła je zamiana, i nie są odhaczone; inaczej (właściciel zmienił osoby w międzyczasie albo ktoś odhaczył) grafik zostaje, a status i powiadomienie mówią o decyzji. Każda zmiana grafiku (prośba, decyzja, wycofanie, edycja, odhaczenie, rezerwacja, usunięcie dyżuru) blokuje najpierw wiersz mieszkania, potem zamianę. Usunięcie dyżuru albo tygodnia najpierw kończy jego zamiany z cofnięciem drugiego dyżuru. Prośby sprzed Etapu 10 (`applied_at` puste) działają po staremu: akceptacja podmienia. Reguła usera zastępuje specyfikację (§4.3, §6, Test 9: „dopiero akceptacja podmienia”); `test_spec9_*` sprawdza nową regułę | U (reguła) / P (warunki cofnięcia) |
| H5 | Właściciel: (a) nadpisanie = edycja przypisania jak dotąd (osoby zmienione od razu, `ACTIVITY` do członków); gdy zmienią się osoby, oczekujące zamiany tego dyżuru kończą się `CANCELLED` bez cofania (decyzja właściciela wygrywa; sama zmiana uwagi, dnia czy rodzaju ich nie rusza); (b) prośba = `POST /api/cleaning-swaps/` z `from_user_id` (osoba przypisana, od której dyżur przechodzi) i `message` jako „uwaga” (do 300 znaków): działa jak zamiana mieszkańca (od razu, adresat potwierdza albo odrzuca z cofnięciem), bez dyżuru w zamian. Właściciel widzi wszystkie zamiany swoich mieszkań (decyduje tylko adresat); lista ma filtry `apartment_id` i `status` | P |
| H6 | Rezerwacja: `POST /api/apartments/{id}/cleaning-bookings/` `{week_start, duty_type_id, assigned_date?, note}` — mieszkaniec (albo właściciel-mieszkaniec) bierze dyżur dla siebie: tydzień musi go obejmować (`not_a_resident`) i nie może być miniony (`invalid_dates`) ani „NIKT” (`slot_skipped`), obowiązek musi być w użyciu (`duty_inactive`), slot powstaje w razie potrzeby; przypisanie z `booked_by`, `ACTIVITY` `CLEANING_BOOKED` do pozostałych (z właścicielem). `DELETE /api/cleaning-bookings/{assignment_id}/`: autor odwołuje własną rezerwację, dopóki jest nieodhaczona i jest w niej sam (`booking_locked`), `ACTIVITY` `CLEANING_UNBOOKED` | P |
| H7 | Panel mieszkańców (właściciel): „Mieszkają teraz”, „Zaplanowani”, „Historia” (zakończone, od najnowszych), w wierszu imię i nazwisko, pokój, daty i długość pobytu, telefon (`tel:`), e-mail (`mailto:`), czynsz, stan dostępu. Dane z bieżącego konta, także gdy osoba mieszka teraz gdzie indziej (bez nazwy tamtego mieszkania). Usunięte konto: `TenancyOut.account_removed = true`, e-mail, nazwisko i telefon `null`, imię z dopiskiem (K8). Lokatorzy bez zmian (D19) | P |
| H8 | „Usuń z mieszkania”: `POST …/tenancies/{id}/remove/` `{end_date?, revoke_access = true}` w jednej transakcji: koniec pobytu (domyślnie dziś), odcięcie dostępu (tylko lokator, nie właściciel), historia i rozliczenia zostają. Pobyt, który się nie zaczął: 409 `tenancy_not_started` (zakończenie dałoby dzień udziału w mediach; zmienia się jego daty). Odcięcie najpóźniej dziś: koniec w przyszłości z odcięciem = 400 `removal_in_future` (na późniejszą wyprowadzkę „Zakończ pobyt”). Przy każdym zakończeniu pobytu (archiwizacja, podmiana, usunięcie, wcześniejsza data końca w edycji) najpierw kończą się oczekujące zamiany osoby dotyczące dyżurów po końcu (dyżur przekazany jej wraca do oddającego; przekazany przez nią zostaje u adresata), potem osoba wypada z nieodhaczonych dyżurów po `end_date` (dyżur bez nikogo znika), chyba że inny jej pobyt obejmuje ten dzień. Odcięcie dostępu i usunięcie konta kończą zamiany tak samo (wszystkie) | P |
| H9 | Statystyki: aplikacja `apps/usage`, `UsageEvent(user, kind VIEW / CLICK, name, route, created_at)`. Nazwy tylko ze słownika aplikacji (nazwy tras, klucze i18n etykiet, `link:<trasa>`), nigdy wpisane treści ani identyfikatory; serwer sprawdza klasę znaków `^[A-Za-z0-9_.:-]{1,120}$` (wielkie litery: klucze w camelCase), słownik pilnuje klient — zmieniony klient mógłby zapisać pojedyncze słowo albo liczbę (bez XSS: widok wstawia tekst). `POST /api/usage/events/` (sesja, CSRF, do 50 zdarzeń na żądanie, bez limitu częstości — H0); `GET /api/usage/stats/?days=1..365` tylko superuser (403 `superuser_only`). Okres 180 dni (`prune_usage` w timerze przypomnień); usunięcie konta odpina zdarzenia od osoby (`user = NULL`). `MeOut.is_superuser`. Enum zdarzeń nazywa się `EventKind` (nazwa `Kind` zderzała się w OpenAPI z rodzajem składnika taryfy) | P |
| H10 | Zbieranie we frontendzie (`lib/usage.ts`): odsłona trasy w `router.afterEach` (nazwa trasy); kliknięcie (faza capture) w `button`, `a`, `[role=menuitem]`, `summary`: `aria-label` albo tekst → klucz i18n z bieżącego języka (odwrotne wyszukiwanie), link aplikacji → `link:<nazwa trasy>`, nic nie pasuje → nie zapisuje. Bufor wysyłany co 15 s i przy ukryciu karty (`fetch` z `keepalive`); tylko z sesją; wyłączone w testach (`MODE=test`) | P |
| H11 | Zakładka „Statystyki” (`/user-stats`, trasa `usage`, `meta.superuser`): w pasku bocznym w sekcji „Administracja” i w „Więcej” na telefonie, tylko dla `me.is_superuser` (guard routera). Treść: aktywni 1 / 7 / 30 dni, odsłony, kliknięcia, wykres dzienny, najczęstsze ekrany i akcje (etykiety tłumaczone z kluczy), tabela użytkowników (imię, e-mail, zdarzenia, ostatnia aktywność) | P |
| H12 | „Duplikuj z poprzedniego” (26.12.2026): `POST …/cleaning-slots/copy-week/` `{week_start}` kopiuje dyżury sprzed 7 dni jako `PENDING`, z notatką, dla prowadzących sprzątanie. Pomija obowiązek wyłączony, taki, który w tym tygodniu już jest (ten sam dzień albo cały tydzień, niezależnie od osoby), i osoby, które wtedy tu nie mieszkają; gdy nie zostaje nic: 409 `nothing_to_copy`. Jedno powiadomienie na cały tydzień (`CLEANING_ROTATION`). Przycisk widać tylko tam, gdzie czegoś brakuje | U (funkcja) / P (reguły) |
| H13 | Odhaczanie w kalendarzu i na liście (`DutyCheck`): osoba wyznaczona ma checkbox bez pytania (także cofnięcie), pozostali ikonę stanu. Prowadzący, który nie jest wyznaczony, zmienia stan w okienku dyżuru, żeby nie odhaczyć cudzego przypadkiem | U (checkbox) / P (prowadzący) |

## Review (zadanie 44)

`flatflow-review` 7/10. Potwierdzone i poprawione:

- Przekazanie dyżuru już odhaczonego (odrzucenie nie mogło go cofnąć): 409 `duty_closed`, sprawdzane pod blokadą mieszkania (H4).
- Koniec pobytu kasował kaskadowo zamianę i dyżur oddającego: najpierw `end_swaps_of` (cofnięcie dyżuru przekazanego odchodzącemu, `CANCELLED`), potem zdejmowanie z dyżurów; usunięcie dyżuru i tygodnia przez właściciela też najpierw kończy zamiany (H8, H4).
- Edycja samej uwagi / dnia przez właściciela kończyła zamianę (dialog zawsze wysyła osoby): tylko zmiana osób (H5).
- „Usuń z mieszkania” dla pobytu niezaczętego dawał dzień udziału w mediach: 409 `tenancy_not_started`; odcięcie z końcem w przyszłości odcinało kogoś, kto jeszcze mieszka: 400 `removal_in_future`, w UI data maks. dziś (H8).
- Jedna kolejność blokad (mieszkanie, potem zamiana) w prośbie, decyzji, wycofaniu, edycji, odhaczeniu, rezerwacji; walidacja prośby pod blokadą.
- Odcięcie i usunięcie konta kończyły zamiany bez `from_user` (prośba właściciela): wspólne `end_swaps_of`.
- Wycofanie zamiany: adresat (który dostał e-mail „dyżur jest Twój”) dostaje e-mail o wycofaniu.
- Wcześniejsza data końca w edycji pobytu też zdejmuje z późniejszych dyżurów.
- Lista zamian z filtrami `apartment_id`, `status` (kalendarz pobiera tylko swoje).
- Statystyki: odsłona tylko po udanej nawigacji; admin bez N+1; „Aktywni (24 h)” zamiast „dziś”.
- Długość pobytu liczy ostatni dzień; `giver` jako jedna właściwość modelu; `book` odrzuca obowiązek wyłączony (`duty_inactive`) i miniony tydzień; test nazwy ciasteczka (`session_cookie_name`); polityka: statystyki „nie zapisują własnych ciasteczek”; przeszkoda usunięcia konta liczy też okresy `CLOSED` (`PUBLISHED_STATES`).

Odrzucone: brak (S4 — serwer pilnuje tylko klasy znaków — opisane w H9).

## Podsumowanie etapu

- Konto: przeszkoda `account_has_unpaid_shares`, ciasteczko `__Host-sessionid` na HTTPS.
- Mieszkańcy: panel z historią, danymi kontaktowymi, anonimowo przy usuniętym koncie, długością pobytu; „Usuń z mieszkania”.
- Sprzątanie: rezerwacje mieszkańców, zamiana od razu z cofnięciem, prośba właściciela z uwagą, nadpisanie właściciela.
- Statystyki: `apps/usage`, zbieranie odsłon i kliknięć, zakładka „Statystyki” dla superusera, retencja 180 dni.
- Bramka (PostgreSQL): ruff, format, mypy 0; pytest 269 passed; vitest 68; E2E 2.
