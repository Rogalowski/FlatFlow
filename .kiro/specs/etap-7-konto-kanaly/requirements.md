# Etap 7 — profil, kanały powiadomień, przekazanie mieszkania, usunięcie konta: wymagania

Źródło: rozmowa z userem (grudzień 2026, plan „Etapy 6–9”, tury 1–5 i „start”), praca ponad
specyfikację (`docs/FlatFlow_Specyfikacja.md` §3 role, §6 powiadomienia, §10 Faza 2: Telegram).
Tryb pracy jak w Etapie 6 (G0): bez pytań w trakcie, decyzje P w `design.md`, pytania Q na koniec.

## R1. Profil: nazwisko i telefon

- R1.1 Nazwisko i telefon (format międzynarodowy, np. `+48…`) są wymagane przy rejestracji
  właściciela, przy zaproszeniu lokatora (także przy „Wymianie lokatora”) i przy przekazaniu
  mieszkania na nowy adres e-mail.
- R1.2 Widzi je tylko właściciel mieszkania i sama osoba (jak e-mail); współlokatorzy widzą imię.
- R1.3 Istniejące konta bez tych danych nie są blokowane: widzą baner „Uzupełnij nazwisko i
  telefon” prowadzący do „Moje konto”; właściciel może uzupełnić puste pola swojego lokatora.
- R1.4 Zaproszenie istniejącego konta niczego w nim nie nadpisuje (uzupełnia tylko puste pola).

## R2. Kanały i preferencje

- R2.1 W aplikacji (In-App) wszystko jak dotąd; e-mail, Telegram i WhatsApp dostają tylko ważne
  zdarzenia (rachunek i korekta, zaległa wpłata, sprzątanie, zamiany, serwis, przekazanie
  mieszkania).
- R2.2 Każdy użytkownik w „Moje konto” włącza i wyłącza kanały (e-mail, Telegram, WhatsApp) dla
  kategorii zdarzeń (rachunki, zakupy, sprzątanie, serwis, konto). Domyślnie e-mail działa jak dziś.
- R2.3 Telegram (oficjalny Bot API): użytkownik łączy konto linkiem do bota z jednorazowym kodem,
  niczego nie wkleja; może się rozłączyć.
- R2.4 WhatsApp przez CallMeBot (darmowy, nieoficjalny): użytkownik podaje numer i swój klucz
  CallMeBot; oba są zaszyfrowane w bazie i nigdy nie wracają w API; „Wyślij test” z limitem.
- R2.5 Wysyłka Telegram / WhatsApp nie spowalnia akcji w aplikacji i nie gubi wiadomości przy
  chwilowej awarii dostawcy (ponowienia).
- R2.6 Przypomnienia serwisowe idą e-mailem i w aplikacji jak dziś, a dodatkowo kanałami, które
  użytkownik włączył.

## R3. Przekazanie mieszkania

- R3.1 Właściciel proponuje przekazanie mieszkania osobie wskazanej e-mailem: mieszkańcowi,
  właścicielowi innych mieszkań, innemu istniejącemu kontu albo nowemu adresowi (wtedy imię,
  nazwisko, telefon, język).
- R3.2 Odbiorca akceptuje albo odrzuca (In-App i e-mail); właściciel może propozycję wycofać.
- R3.3 Po akceptacji odbiorca jest właścicielem; dane do przelewu (IBAN, odbiorca, BLIK) są
  wyczyszczone; role pobytów zamienione (stary właściciel mieszkający dalej = lokator); rozliczenia
  i wpłaty bez zmian; członkowie dostają informację.

## R4. Usunięcie konta

- R4.1 Użytkownik usuwa konto sam, po potwierdzeniu linkiem z e-maila.
- R4.2 Historia zostaje (zakupy, udziały, dziennik zmian); konto zostaje zanonimizowane: samo imię
  wyświetlane jako „Jacek (usunięty użytkownik)” / „Jacek (deleted user)” w języku oglądającego;
  nazwisko, telefon, e-mail usunięte; logowanie niemożliwe, sesje zakończone.
- R4.3 Przeszkody (z jasnym komunikatem): trwający lub przyszły pobyt (archiwizuje właściciel),
  mieszkanie z innymi członkami albo z historią (najpierw przekazanie), ostatni superuser. Puste
  własne mieszkanie znika razem z kontem.
- R4.4 Ten sam e-mail może później założyć nowe, osobne konto.

## R5. Jakość

- R5.1 Testy (backend przez HTTP, vitest), 9 testów specyfikacji i E2E zielone; nowa zależność
  `cryptography` w locku z hashami.
- R5.2 Pełna bramka na PostgreSQL, review, podsumowanie, lista kroków dla usera (bot, klucze
  `.env`, łączność VPS, deploy z nowym timerem).
