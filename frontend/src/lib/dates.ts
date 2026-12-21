/** Calendar arithmetic on `YYYY-MM-DD` strings in local time (weeks run Monday to Sunday). */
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

/** The Monday of the week of a date. */
export function mondayOf(iso: string): string {
  const weekday = (parse(iso).getDay() + 6) % 7 // Monday 0 ... Sunday 6
  return addDays(iso, -weekday)
}

export function firstOfMonth(iso: string): string {
  return `${iso.slice(0, 7)}-01`
}

export function addMonths(iso: string, months: number): string {
  const at = parse(firstOfMonth(iso))
  at.setMonth(at.getMonth() + months)
  return isoDate(at)
}
