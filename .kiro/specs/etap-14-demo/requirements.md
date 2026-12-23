# Etap 14 — wymagania: publiczne demo

Decyzja usera z 23.12.2026: demo dostępne publicznie, osobne dla każdego.

- R1 Przycisk „Wypróbuj demo” na stronie głównej (PL i EN) i przy logowaniu. Bez podawania e-maila.
- R2 Każdy dostaje własną kopię: tymczasowe konto i trzy przykładowe mieszkania (rodzina,
  współlokatorzy, wynajem) w swoim języku. Może w niej wszystko zmieniać.
- R3 Po 24 godzinach kopia znika. Można ją też zakończyć wcześniej, wtedy znika od razu.
- R4 Demo nie wysyła maili, zaproszeń ani wiadomości i nie łączy się z prawdziwymi kontami.
- R5 Osobny przegląd bezpieczeństwa.

## Kryteria akceptacji

- Dwie osoby w demo nie widzą swoich danych (404), a prawdziwe mieszkania są dla nich niewidoczne.
- E-mail wpisany w demo nie trafia do bazy i nie zdradza, czy konto istnieje.
- Usunięcie kopii przywraca bazę do stanu sprzed demo, cokolwiek w niej zrobiono.
- Bez `ALLOW_DEMO=True` nie ma przycisku, a endpoint odpowiada 403.
- `seed_2026` i `seed_history` dają te same dane co wcześniej.
