/** Shared types and helpers of the cleaning calendar. */
import type { Schemas } from '@/api/client'
import { addDays } from '@/lib/dates'

export type Slot = Schemas['SlotOut']
export type Assignment = Schemas['AssignmentOut']
export type Duty = Schemas['DutyOut']
export type Tenancy = Schemas['TenancyOut']
export type Person = Schemas['PersonOut']

/** The seven days of a week from its first day. */
export function weekDays(start: string): string[] {
  return Array.from({ length: 7 }, (_, i) => addDays(start, i))
}

/** People living in the apartment on any day of the week (as the backend checks it). */
export function residentsOfWeek(tenancies: Tenancy[], start: string): Person[] {
  const end = addDays(start, 6)
  const people = new Map<number, Person>()
  for (const t of tenancies) {
    if (t.start_date <= end && (!t.end_date || t.end_date >= start)) {
      people.set(t.user_id, { id: t.user_id, display_name: t.display_name, color_hex: t.color_hex })
    }
  }
  return [...people.values()]
}
