# Etap 12 — Kwaternik: nowa nazwa, logo i wygląd: wymagania

Źródło: wiadomość usera z 22.12.2026: „upgrade ui, zamiast lasu może wnętrza pokoi, ale takie ładne
nowoczesne, wykorzystaj wgrane pluginy (UI, Pixabay do zdjęć), aby zrobić ulepszone UI aplikacji.
Dodatkowo zmień nazwę aplikacji na »Kwaternik«, zmień ikonę i logo, design. Zmiana nazwy na poziomie
UI aplikacji oraz domeny: kwaternik.mikrus.dev”.

## 1. Nazwa

- 1.1 Użytkownik widzi wszędzie „Kwaternik”: aplikacja, strony publiczne, tytuły kart, maile, PDF,
  podgląd linku, manifest. W polskich zdaniach nazwa jest odmieniona albo stoi po słowie „aplikacja”
  / „serwis”.
- 1.2 Nazwa techniczna zostaje (repozytorium, baza, użytkownik i katalog na serwerze, usługi
  systemd, `FLATFLOW_*`, `flatflow.E00x`): jej zmiana nic nie daje użytkownikowi, a rusza serwer.
- 1.3 Adres `https://kwaternik.mikrus.dev`; stary `flatflow.mikrus.dev` działa w okresie przejściowym
  (linki w wysłanych mailach).

## 2. Wygląd

- 2.1 Zdjęcia nowoczesnych wnętrz zamiast krajobrazów, zapisane w repo (CSP `img-src 'self'`),
  z licencją do użytku w aplikacji.
- 2.2 Nowe logo i ikony. Paleta i Light Mode bez zmian (reguła 7), motyw kolorów użytkownika działa
  jak dotąd.
- 2.3 Bez zmian zachowania: trasy, nazwy przycisków i testy E2E zostają.

## 3. Jakość

- 3.1 Widoki obejrzane na 1440 px i 390 px; kontrast tekstu co najmniej 4,5:1, widoczny fokus.
- 3.2 Pełna bramka, zrzuty pulpitu na stronę główną od nowa, przegląd `/review-ff`.
