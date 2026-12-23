# Etap 13 — dla kogo jest Mieszkownik, wywóz śmieci i nowy wygląd: wymagania

Źródło: wiadomość usera z 23.12.2026: aplikacja ma być też dla rodzin („do pilnowania wydatków
mieszkania i serwisu”), prostsza i darmowa („bez KSeF i innych narzędzi, sam wybierasz, do czego chcesz
użyć aplikacji”), z kalendarzem wywozu śmieci, miejscem na dobrowolną wpłatę i bez kodu QR; media i
ręczne taryfy zostają. Plan zatwierdzony tego samego dnia. Potem user dodał: wybór części dla
współprowadzącego, pierwszy dzień tygodnia i czytelniejszy grafik, ciemny motyw z nawigacji, nową nazwę,
logo, kolory i font (rozdziały 2, 5 i 6).

## 1. Rodzaj mieszkania

- 1.1 Przy tworzeniu mieszkania wybiera się Rodzinę, Współlokatorów albo Wynajem oraz części aplikacji
  (Media, Zakupy, Sprzątanie, Serwis, Śmieci; co najmniej jedna). Obie rzeczy można zmienić w
  ustawieniach.
- 1.2 Rodzina: koszty domu i wykresy, bez udziałów, czynszu, terminów i wpłat; wszyscy domownicy widzą
  zatwierdzone miesiące. Pokoje są ukryte.
- 1.3 Współlokatorzy: rozliczenie jak w Wynajmie, prowadzi je jeden z mieszkańców.
- 1.4 Wynajem i wszystkie mieszkania sprzed Etapu 13 działają bez zmian, ze wszystkimi częściami.
- 1.5 Wyłączona część znika z menu i pulpitu i nie wysyła przypomnień; dane zostają.

## 2. Osoby i uprawnienia

- 2.1 W Rodzinie i u Współlokatorów prowadzący zaznacza przy osobie części, które ma z nim prowadzić:
  media, zakupy, sprzątanie, serwis, śmieci. W pozostałych ta osoba może tyle, co każdy. Osoby, numer konta, rodzaj, części, usunięcie i przekazanie mieszkania
  zostają przy prowadzącym.
- 2.2 W Rodzinie osobę można dodać samym imieniem; po dopisaniu e-maila dostaje zaproszenie.
- 2.3 Nazwisko i telefon są obowiązkowe tylko dla lokatora w Wynajmie. Rejestracja: imię i e-mail.

## 3. Uproszczenia

- 3.1 Bez kodu QR, Google Pay i Apple Pay. Zostają numer konta, odbiorca, tytuł i BLIK z „Kopiuj”.
- 3.2 Link na dobrowolną wpłatę, widoczny tylko, gdy jest ustawiony.

## 4. Wywóz śmieci

- 4.1 Terminy wpisane ręcznie (pojedynczo albo co N tygodni) lub wczytane z pliku `.ics`; pojedynczy
  odbiór można przesunąć (np. przez święto).
- 4.2 Przypomnienie wieczorem przed odbiorem, raz na osobę i dzień; kafel z najbliższymi odbiorami.
- 4.3 Informacja, skąd wziąć terminy, z linkiem do EcoHarmonogramu. Aplikacja nie pobiera z niego danych.

## 5. Kalendarz sprzątania

- 5.1 Można wybrać, od którego dnia zaczyna się tydzień (domyślnie poniedziałek).
- 5.2 Imiona i zadania w grafiku są czytelne przy każdym kolorze osoby i obowiązku, też białym.

## 6. Wygląd i nazwa

- 6.1 Nazwa Mieszkownik, logo „dwa domki” i paleta z plansz usera w aplikacji, mailach, PDF, ikonach i
  podglądzie linku.
- 6.2 Pulpit ma kolorowe kafle z rysunkami; menu i układ pozostałych stron zostają.
- 6.3 Jasny i ciemny motyw przełączany w nawigacji; wybór zostaje po przeładowaniu, bez mignięcia jasnej
  strony.
- 6.4 Większe litery i czytelniejszy font z polskimi znakami; kontrast tekstu co najmniej 4,5:1.

## 7. Strona główna i jakość

- 7.1 Strona główna PL / EN i polityka prywatności opisują trzy grupy odbiorców, wybór części, śmieci
  i to, że aplikacja jest darmowa.
- 7.2 9 testów specyfikacji i `seed_2026` bez zmian wyników; widoki obejrzane na 1440 px i 390 px dla
  trzech rodzajów mieszkań.
- 7.3 Seedy z arkusza (`seed_2026`, `seed_history`) dają te same dane co przed Etapem 13. Nowe funkcje
  pokazuje osobny `seed_dev`, tylko na komputerze developera.
