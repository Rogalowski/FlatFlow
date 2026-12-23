/** The sections of an apartment in the side bar (desktop) and the bottom bar (phone). */
import { CalendarDays, FileText, House, Recycle, Settings, ShoppingCart, Wrench, Zap, type LucideIcon } from '@lucide/vue'

import type { Schemas } from '@/api/client'
import type { Membership, Module } from '@/stores/session'

/** The colour of a section (`SectionIcon.vue`, `--color-tone-*` in main.css). */
export type Tone = 'billing' | 'expenses' | 'cleaning' | 'maintenance' | 'waste' | 'other'

export interface Section {
  /** Route name, also the i18n key `nav.<name>`. */
  name: 'dashboard' | 'billing' | 'expenses' | 'cleaning' | 'maintenance' | 'waste' | 'reports' | 'settings'
  icon: LucideIcon
  tone: Tone
  /** Only for the owner of the apartment. */
  owner?: boolean
  /** Shown when the apartment uses any of these modules (stage 13). */
  modules?: readonly Module[]
  /** On a phone: always in the "More" menu, never in the bottom bar. */
  more?: boolean
  /** Other routes of the section that keep its entry highlighted. */
  includes?: readonly string[]
}

export const SECTIONS: readonly Section[] = [
  { name: 'dashboard', icon: House, tone: 'other' },
  { name: 'billing', icon: Zap, tone: 'billing', modules: ['BILLING'], includes: ['period', 'charts', 'tariffs'] },
  { name: 'expenses', icon: ShoppingCart, tone: 'expenses', modules: ['EXPENSES'] },
  { name: 'cleaning', icon: CalendarDays, tone: 'cleaning', modules: ['CLEANING'] },
  { name: 'maintenance', icon: Wrench, tone: 'maintenance', modules: ['MAINTENANCE'] },
  { name: 'waste', icon: Recycle, tone: 'waste', modules: ['WASTE'] },
  { name: 'reports', icon: FileText, tone: 'other', modules: ['BILLING', 'EXPENSES'], more: true },
  { name: 'settings', icon: Settings, tone: 'other', owner: true, more: true },
]

/** What an apartment may use, in the order of the app; switched on when it is created. */
export const MODULES: readonly { value: Module; icon: LucideIcon; tone: Tone }[] = [
  { value: 'BILLING', icon: Zap, tone: 'billing' },
  { value: 'EXPENSES', icon: ShoppingCart, tone: 'expenses' },
  { value: 'CLEANING', icon: CalendarDays, tone: 'cleaning' },
  { value: 'MAINTENANCE', icon: Wrench, tone: 'maintenance' },
  { value: 'WASTE', icon: Recycle, tone: 'waste' },
]

/** The bottom bar of a phone has room for this many sections (and "More"). */
const BAR = 4

/** Whether the apartment uses any of the modules; without a list: always. */
export function usesAny(membership: Membership | null | undefined, modules?: readonly Module[]): boolean {
  return !modules || modules.some((m) => membership?.modules.includes(m))
}

/** The sections of an apartment for this person, and which of them fit in the bottom bar. */
export function sectionsOf(membership: Membership | null | undefined): { all: Section[]; bar: Section[]; more: Section[] } {
  const all = SECTIONS.filter((s) => (!s.owner || membership?.is_owner) && usesAny(membership, s.modules))
  const bar = all.filter((s) => !s.more).slice(0, BAR)
  return { all, bar, more: all.filter((s) => !bar.includes(s)) }
}

/** What the person is here (an i18n key): in a rental the owner and the tenants, elsewhere who
 *  runs the home, who helps and who just lives there. */
export function roleKey(m: Pick<Membership, 'is_owner' | 'manages' | 'kind'>): string {
  if (m.kind === 'RENTAL') return m.is_owner ? 'shell.owner' : 'shell.resident'
  if (m.is_owner) return 'shell.lead'
  if (m.manages.length) return 'shell.coLead'
  return m.kind === 'FAMILY' ? 'shell.member' : 'shell.resident'
}

/** The same from a card of the overview, which also knows a former tenant and an owner living in
 *  their rental. */
export function cardRoleKey(card: Pick<Schemas['ApartmentCardOut'], 'kind' | 'role'>, mine?: Membership): string {
  return mine && card.kind !== 'RENTAL' && card.role !== 'FORMER' ? roleKey(mine) : `shell.role.${card.role}`
}
