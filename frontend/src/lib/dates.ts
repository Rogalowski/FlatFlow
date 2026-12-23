/** Calendar arithmetic on `YYYY-MM-DD` strings in local time. */
import { isoDate } from '@/lib/format'

export function parse(iso: string): Date {
  const [year, month, day] = iso.slice(0, 10).split('-').map(Number)
  return new Date(year!, month! - 1, day!)
}

export function addDays(iso: string, days: number): string {
  const at = parse(iso)
  at.setDate(at.getDate() + days)
  return isoDate(at)
}

/** The first day of the week of a date; `startsOn`: 0 = Monday ... 6 = Sunday, as in the API. */
export function weekOf(iso: string, startsOn: number): string {
  const weekday = (parse(iso).getDay() + 6) % 7
  return addDays(iso, -((weekday - startsOn + 7) % 7))
}

export function firstOfMonth(iso: string): string {
  return `${iso.slice(0, 7)}-01`
}

export function addMonths(iso: string, months: number): string {
  const at = parse(firstOfMonth(iso))
  at.setMonth(at.getMonth() + months)
  return isoDate(at)
}
