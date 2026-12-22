# Etap 7 — zadania

- [x] 14. Spec etapu (`requirements.md`, `design.md` K0–K9, `tasks.md`)
- [x] 15. Nazwisko i telefon w profilu (K7, K9) + testy (`User.last_name` / `phone`, migracja `accounts` 0005, `Phone` E.164, baner w `AppShell`, pola właściciela w edycji pobytu; pytest 207, vitest 45)
- [x] 16. Preferencje kanałów (e-mail) (K1) + testy (`NotificationSettings`, `EVENTS`, `GET/PATCH /api/notifications/settings/`, `ChannelsPanel` w „Moje konto”)
- [x] 17. Kolejka dostaw i Telegram (K2, K3) + testy (`NotificationDelivery`, `deliver_notifications`, `telegram.py` na `urllib`, `/api/notifications/telegram/{link,check}/`, timer `${SERVICE}-deliver` w `deploy.sh`, README §7)
- [x] 18. WhatsApp (CallMeBot) z szyfrowaniem (K4) + testy (`cryptography~=51.0` w locku z hashami, `apps/core/crypto.py`, `whatsapp.py`, `PUT/DELETE /api/notifications/whatsapp/`, test 3 / 10 min, `check --deploy` E008; pytest 213, vitest 48)
- [x] 19. Przekazanie mieszkania (K5) + testy (`OwnershipTransfer`, `/api/apartments/{id}/transfer/`, `/api/ownership-transfers/` + `respond/`, `cancel/`, `OWNERSHIP_OFFERED` / `OWNERSHIP_DECIDED`, odpowiedź w dzwonku, `TransferPanel` w ustawieniach; pytest 216, vitest 49)
- [x] 20. Usunięcie konta i `person_name` (K6, K8) + testy (`apps/accounts/deletion.py`, `naming.py`, `User.removed_at`, token `DELETE`, `GET /api/auth/me/deletion/`, `POST /api/auth/me/delete-request/`, `POST /api/auth/delete-account/`, `/auth/delete`; pełna bramka: pytest 221, vitest 51, E2E 1)
- [x] 21. Koniec etapu: pełna bramka, review, podsumowanie, kroki dla usera (review 7/10, 3 blokery poprawione, K14–K15; pełna bramka: pytest 228, vitest 51, E2E 1)
