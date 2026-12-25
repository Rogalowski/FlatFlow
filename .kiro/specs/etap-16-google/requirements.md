# Etap 16 — wymagania: logowanie przez Google

Prośba usera z 25.12.2026: „dodajmy też możliwość zalogowania się przez google lub facebook”.

- R1 Logowanie i zakładanie konta przyciskiem dostawcy, bez czekania na mail.
- R2 Dotychczasowe logowanie (link i kod z maila) działa bez zmian.
- R3 Formularz rejestracji sprawdza, czy nie wypełnia go robot (Cloudflare Turnstile; prośba usera z
  25.12.2026: „to może warto dodać do rejestracji?”).
- R4 Statystyki odwiedzin w Umami (prośba usera z 25.12.2026: „dodajmy umami”).
- R5 Jeden adres: `www.mieszkownik.pl` prowadzi na `mieszkownik.pl` (user, 25.12.2026).

## Kryteria akceptacji

- Osoba z kontem wchodzi jednym przyciskiem na to samo konto, którego adres potwierdził Google.
- Osoba bez konta podaje tylko imię; konto powstaje dopiero po tym kroku i tylko przy włączonej
  publicznej rejestracji.
- Adres, za który Google nie ręczy, nikogo nie loguje: strona kieruje do linku z maila.
- Kto stracił dostęp (`access_revoked`) albo ma wyłączone konto, nie wejdzie też przez Google.
- Bez kluczy w `.env` przycisku nie ma, a endpointy odmawiają.
- Od Google bierzemy tylko adres e-mail; nic nowego nie trafia do bazy.
- Z kluczami Turnstile żądanie rejestracji bez dobrego tokenu nie zakłada konta, nie wysyła maila i nie zużywa
  limitu rejestracji całego serwera. Bez kluczy formularz działa jak dotąd i nic nie idzie do Cloudflare.
- Do Umami nie trafia żaden ekran po zalogowaniu, token z linku ani treść wpisana przez człowieka; polityka
  prywatności mówi, co trafia.
- Link na `www` otwiera tę samą stronę pod `mieszkownik.pl`, razem z tokenem z maila.
