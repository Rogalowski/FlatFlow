# Etap 8 — widoczność danych, raporty PDF, pulpit: wymagania

Źródło: rozmowa z userem (grudzień 2026, plan „Etapy 6–9”), praca ponad specyfikację
(`docs/FlatFlow_Specyfikacja.md` §3 role, §8 widoki: Pulpit, §7 PDF rachunku). Tryb pracy jak w
Etapach 6–7 (G0): bez pytań w trakcie, decyzje P w `design.md`, pytania Q na koniec całości.

## 1. Widoczność danych wrażliwych

- 1.1 Właściciel decyduje w ustawieniach mieszkania, czy mieszkańcy widzą rozliczenia innych osób
  (dni, wagi, rozbicie mediów) i osobno, czy widzą czynsze innych (czynsz, korekta, razem, wpłaty
  i stan płatności innych, czynsz pobytu współlokatora).
- 1.2 Domyślnie obie opcje wyłączone: mieszkaniec widzi tylko swój udział (jak dziś).
- 1.3 Udział, PDF rachunku i kod QR innej osoby nigdy nie są dostępne mieszkańcowi (404).
- 1.4 Żadna kwota, z której da się wyliczyć cudzy czynsz, nie wychodzi bez zgody właściciela.

## 2. Raporty PDF

- 2.1 Raport za miesiąc albo za rok, z zakresem: media, zakupy albo wszystko; w języku PL lub EN.
- 2.2 Raport może pobrać każdy członek mieszkania (właściciel i mieszkańcy, także byli, dopóki mają
  dostęp); zawiera dokładnie to, co dana osoba widzi w aplikacji (punkt 1).
- 2.3 Media w raporcie: tylko opublikowane rozliczenia, także dla właściciela. „Odblokowanie”
  miesiąca = publikacja okresu; powiadomienie o rachunku prowadzi też do raportu.
- 2.4 Sumy co do grosza zgodne z rozliczeniami; teksty użytkownika nie psują PDF-u.
- 2.5 Strona „Raporty” w nawigacji mieszkania (formularz: miesiąc / rok, zakres, język).

## 3. Pulpit i lista mieszkań

- 3.1 Nowy pulpit mieszkania z jednego zapytania: media (ostatni opublikowany miesiąc, zmiana do
  poprzedniego, wykres 6 miesięcy), do zapłaty (mieszkaniec: własny udział; właściciel: do
  odebrania i zaległości), zakupy (suma roku i miesiąca, ranking, kto kupuje), sprzątanie (4
  tygodnie, moja najbliższa kolejka, stan bieżącego tygodnia, niezaplanowane tygodnie z przyciskiem
  dla właściciela), serwis (3 najbliższe terminy), ostatnie zmiany (5 wpisów dziennika).
- 3.2 Mieszkaniec nie widzi na pulpicie cudzych kwot ponad punkt 1.
- 3.3 Przełącznik mieszkań w pasku górnym pokazuje więcej danych: adres, rola, okładka / motyw,
  liczba mieszkańców, kwota do zapłaty albo do odebrania, najbliższe sprzątanie; działa z klawiatury.
- 3.4 Układ na telefonie i desktopie (≥ lg) według makiety w `design.md`; stany ładowania, błędu i
  pustych danych.

## 4. Jakość

- 4.1 Testy backendu przez HTTP (macierz widoczności: właściciel, mieszkaniec z flagami i bez,
  były mieszkaniec, obcy 404; liczba zapytań pulpitu i listy), vitest dla nowych widoków.
- 4.2 Pełna bramka na PostgreSQL z E2E, zrzuty ekranów pulpitu (desktop i telefon), review,
  podsumowanie.
