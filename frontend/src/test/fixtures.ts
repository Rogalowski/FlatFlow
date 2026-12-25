/** Shared test data: the logged-in user and a session on apartment 1. */
import type { Pinia } from 'pinia'

import type { Schemas } from '@/api/client'
import { useSessionStore, type Membership } from '@/stores/session'

/** My access to an apartment: by default a resident of a rental that uses every module. */
export function membership(fields: Partial<Membership> = {}): Membership {
  return {
    id: 1,
    name: 'Na Krzywka',
    is_owner: false,
    manages: fields.is_owner ? ['BILLING', 'EXPENSES', 'CLEANING', 'MAINTENANCE', 'WASTE'] : [],
    kind: 'RENTAL',
    modules: ['BILLING', 'EXPENSES', 'CLEANING', 'MAINTENANCE', 'WASTE'],
    week_starts_on: 0,
    ...fields,
  }
}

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
  apartments: [membership()],
  unread_notifications: 0,
  demo_until: null,
}

/** The public settings of the server: no sign-up, no demo, no Google, no donations. */
export const CONFIG: Schemas['ConfigOut'] = {
  app_name: 'Mieszkownik',
  allow_public_signup: false,
  allow_demo: false,
  google_login: false,
  turnstile_site_key: '',
  languages: ['pl', 'en'],
  donate_url: '',
  contact_email: 'kontakt@example.com',
}

/** Log ``ME`` in on apartment 1, as its owner or as a resident; ``fields``: its kind, modules... */
export function signIn(pinia: Pinia, owner = false, fields: Partial<Membership> = {}): void {
  const session = useSessionStore(pinia)
  session.me = { ...ME, apartments: [membership({ is_owner: owner, ...fields })] }
  session.apartmentId = 1
}
