# Etap 11 — modernizacja UI i strona główna „portfolio”: wymagania

Źródło: wiadomość usera z 22.12.2026: „modernizacja UI, śliczna według korporacyjnych standardów,
ładna z grafikami (krajobrazy), ładny layout” oraz „https://flatflow.mikrus.dev/ od razu
przekierowuje do login: na stronie głównej przedstawienie aplikacji, czym jest, dla kogo
(głównie dla studentów, którzy szukają kontroli wspólnych wydatków, porządków i opłat za media;
również dla właścicieli mieszkań), wypełnij portfolio strony, wymyśl najlepszą reklamę”. Tryb
pracy bez pytań, decyzje P w `design.md`.

## 1. Strona główna (publiczna, PL / EN)

- 1.1 Pod `/` gość widzi stronę o aplikacji, nie logowanie (na serwerze po deployu Etapów 9–11;
  dziś działa tam starsza wersja).
- 1.2 Treść: czym jest FlatFlow, dla kogo (studenci i współlokatorzy na pierwszym miejscu,
  właściciele mieszkań na wynajem, właściciel mieszkający z lokatorami), jakie problemy
  rozwiązuje, funkcje, jak zacząć, zrzuty ekranu, prywatność, pytania i odpowiedzi, wezwanie do
  działania; tylko prawdziwe obietnice (bez cen, „za darmo” i lokalizacji serwera).
- 1.3 Ilustracje krajobrazów; strona bez JavaScriptu, zgodna z CSP, SEO jak w Etapie 9.

## 2. Wygląd aplikacji

- 2.1 Spójny, „korporacyjny” układ: pasek boczny, nagłówki stron, karty, puste stany, ekrany
  logowania z ilustracją; tylko Light Mode i paleta Biophilic Modern (reguła 7).
- 2.2 Ilustracje krajobrazów z własnej domeny (CSP `img-src 'self'`), bez obcych zasobów.
- 2.3 Bez zmian zachowania: testy E2E, vitest i zrzuty przechodzą; teksty przez i18n.

## 3. Jakość

- 3.1 Zrzuty widoków (`pytest -m screens`) obejrzane po zmianach; zrzuty pulpitu na stronę
  główną (`pytest -m landing`) od nowa.
- 3.2 Pełna bramka na PostgreSQL, review, podsumowanie całości z pytaniami i krokami usera.
