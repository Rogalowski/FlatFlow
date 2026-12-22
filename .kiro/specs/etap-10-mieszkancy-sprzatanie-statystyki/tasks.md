# Etap 10 — zadania

- [x] 37. Spec etapu (`requirements.md`, `design.md` H0–H11, `tasks.md`), odpowiedzi usera na pytania Q zapisane (H0)
- [x] 38. Konto według rekomendacji (H2, H3): przeszkoda `account_has_unpaid_shares`, ciasteczko `__Host-sessionid` na HTTPS, polityka prywatności (ciasteczka, statystyki użytkowania) + testy
- [x] 39. Mieszkańcy (H7, H8): `TenancyOut.account_removed`, `remove/`, osoba wypada z przyszłych dyżurów po końcu pobytu, panel z historią i danymi kontaktowymi, „Usuń z mieszkania” + testy (`test_the_owner_removes_a_person_and_keeps_the_history`, `residents.spec.ts`)
- [x] 40. Sprzątanie — backend (H4–H6): migracja `0002` (`applied_at`, `from_user`, `booked_by`), rezerwacje, zamiana od razu z cofnięciem, prośba właściciela z uwagą, nadpisanie kończy zamiany, powiadomienia PL/EN + testy (nowy `test_spec9_*`, cofnięcie, prośba właściciela, rezerwacje, starsze prośby)
- [x] 41. Sprzątanie — frontend: rezerwacja dla mieszkańca (`BookingDialog`), teksty zamiany, prośba właściciela z uwagą (`SwapDialog owner`), lista zamian (właściciel widzi wszystkie) + vitest (`cleaning.spec.ts`)
- [x] 42. Statystyki — backend (H9): `apps/usage`, zapis zdarzeń, zestawienie dla superusera, `prune_usage` w timerze, `MeOut.is_superuser`, anonimizacja przy usunięciu konta, polityka prywatności + testy (`test_usage.py`)
- [x] 43. Statystyki — frontend (H10, H11): `lib/usage.ts` (odsłony i kliknięcia), zakładka „Statystyki” (`/user-stats`) tylko dla superusera + vitest (`usage.spec.ts`), E2E CSP z `/user-stats`
- [x] 44. Koniec etapu: pełna bramka z E2E, review, podsumowanie (pytest 269, vitest 68, E2E 2 na PostgreSQL; review 7/10 — poprawki w `design.md`, „Review”)
