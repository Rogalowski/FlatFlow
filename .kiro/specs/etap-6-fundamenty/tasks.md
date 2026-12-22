# Etap 6 — zadania

- [x] 1. Spec etapu (`requirements.md`, `design.md`, `tasks.md`), decyzje G0–G7
- [x] 2. Poprawka rejestracji: `may_create_apartment`, `MeOut.can_create_apartment`, SPA czyta pole (G1) + testy (188 + 35)
- [x] 3. Potwierdzenia w Serwisie i Zakupach (G2) + testy widoków (`MaintenanceView.spec.ts`, `ExpensesView.spec.ts`; 38 vitest)
- [x] 4. Stronicowane API powiadomień, dzwonek z 5 pozycjami (G3) + testy (`apps/core/pagination.py`, indeks `notif_recipient_newest`)
- [x] 5. Widok „Wszystkie powiadomienia” (`/notifications`, doczytywanie) + testy (`usePages`, `LoadMore`, `NotificationItem`; 41 vitest)
- [x] 6. Aplikacja `audit` podpięta do zakupów (G4) + API + testy (`apps/audit`, `GET /api/apartments/{id}/audit/?module=&object_id=&action=`)
- [x] 7. Panel „Historia zmian” w Zakupach (`AuditPanel`) + testy (43 vitest)
- [x] 8. Serwis w serwisach, dziennik i historia wykonań + panel + testy (`add_item` / `update_item` / `delete_item` / `mark_done(actor)`; ręczna zmiana daty zeruje `last_notified_at`)
- [x] 9. Zdarzenie `ACTIVITY` (dziennik → wszyscy poza autorem, G5) + testy (`notify_members`, `notify(context=funkcja języka)`, `audit.describe` PL/EN)
- [x] 10. `ACTIVITY` dla sprzątania i mieszkańców + testy (odhaczenie i cofnięcie, rotacja, dodanie i zmiana przypisania, wycofana zamiana, wprowadzka, wyprowadzka; bez czynszów)
- [x] 11. Nowa wersja taryfy z poprzednich cen, przepięcie szkiców (G6) + testy (`catalog._repin_drafts`, `TariffDialog` z `from`)
- [x] 12. Nowy okres z mediami, `reading_missing`, E2E Grudnia (G7) + testy (`with_entries`, `missing_utilities`, pytanie przy publikacji; E2E edytuje pozycje zamiast je dodawać)
- [x] 13. Koniec etapu: pełna bramka (PostgreSQL: pytest 203, vitest 44, E2E 1), review `flatflow-review` 7/10, poprawki (bloker `access_revoked` w `ACTIVITY`, G6 zawężone, brakujące testy), podsumowanie w `design.md`
