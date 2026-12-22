/** The sections of an apartment in the side bar (desktop) and the bottom bar (phone). */
import { CalendarDays, FileText, House, Settings, ShoppingCart, Wrench, Zap, type LucideIcon } from '@lucide/vue'

export interface Section {
  /** Route name, also the i18n key `nav.<name>`. */
  name: 'dashboard' | 'billing' | 'expenses' | 'cleaning' | 'maintenance' | 'reports' | 'settings'
  icon: LucideIcon
  /** Only for the owner of the apartment. */
  owner?: boolean
  /** On a phone: in the "More" menu instead of the bottom bar. */
  more?: boolean
  /** Other routes of the section that keep its entry highlighted. */
  includes?: readonly string[]
}

export const SECTIONS: readonly Section[] = [
  { name: 'dashboard', icon: House },
  { name: 'billing', icon: Zap, includes: ['period', 'charts', 'tariffs'] },
  { name: 'expenses', icon: ShoppingCart },
  { name: 'cleaning', icon: CalendarDays },
  { name: 'maintenance', icon: Wrench, more: true },
  { name: 'reports', icon: FileText, more: true },
  { name: 'settings', icon: Settings, owner: true, more: true },
]
