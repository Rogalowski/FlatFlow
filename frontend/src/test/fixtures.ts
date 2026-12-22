/** Shared test data: the logged-in user and a session on apartment 1. */
import type { Pinia } from 'pinia'

import type { Schemas } from '@/api/client'
import { useSessionStore } from '@/stores/session'

export const ME: Schemas['MeOut'] = {
  id: 7,
  email: 'ola@example.com',
  display_name: 'Ola',
  last_name: 'Nowak',
  phone: '+48600100200',
  preferred_language: 'pl',
  color_hex: '#2563EB',
  theme_from_color: false,
  is_staff: false,
  is_superuser: false,
  can_create_apartment: false,
  apartments: [{ id: 1, name: 'Na Krzywka', is_owner: false }],
  unread_notifications: 0,
}

/** Log ``ME`` in on apartment 1, as its owner or as a resident. */
export function signIn(pinia: Pinia, owner = false): void {
  const session = useSessionStore(pinia)
  session.me = { ...ME, apartments: [{ id: 1, name: 'Na Krzywka', is_owner: owner }] }
  session.apartmentId = 1
}
