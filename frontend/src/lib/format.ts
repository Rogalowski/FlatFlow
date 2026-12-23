/**
 * Display helpers. Amounts arrive from the API as decimal strings and are formatted from the
 * string itself (Intl.NumberFormat v3), never through a float (design F4).
 */
import type { Locale } from '@/i18n'

const TAGS: Record<Locale, string> = { pl: 'pl-PL', en: 'en-GB' }
const DASH = '\u2014'

function decimal(value: string): Intl.StringNumericLiteral {
  return value as Intl.StringNumericLiteral
}

/** `"12345.5"` → `12 345,50 zł` (pl) / `PLN 12,345.50` (en). */
export function money(amount: string | null | undefined, locale: Locale, currency = 'PLN'): string {
  if (amount == null || amount === '') return DASH
  return new Intl.NumberFormat(TAGS[locale], { style: 'currency', currency }).format(
    decimal(amount),
  )
}

/** A unit price with up to 6 decimals: `"0.056820"` → `0,05682 zł`. */
export function rate(amount: string, locale: Locale, currency = 'PLN'): string {
  return new Intl.NumberFormat(TAGS[locale], {
    style: 'currency',
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  }).format(decimal(amount))
}

/** A decimal with a fixed number of places: `"0.9999"` with 4 → `0,9999` (never rounded to 1). */
export function fixed(value: string, places: number, locale: Locale): string {
  return new Intl.NumberFormat(TAGS[locale], { minimumFractionDigits: places, maximumFractionDigits: places }).format(
    decimal(value),
  )
}

/** A measured quantity with up to 3 decimals: `"10.500"` → `10,5`. */
export function quantity(value: string | null | undefined, locale: Locale): string {
  if (value == null || value === '') return DASH
  return new Intl.NumberFormat(TAGS[locale], { maximumFractionDigits: 3 }).format(decimal(value))
}

/** A unit as typed in the utility (`m3`, `kWh`) with the superscript: `m3` → `m³`. */
export function unitLabel(unit: string): string {
  return unit.replace(/\bm([23])$/, (_, power: string) => (power === '2' ? 'm²' : 'm³'))
}

/** `"0.2971"` → `29,71%`. */
export function percent(fraction: string, locale: Locale): string {
  return new Intl.NumberFormat(TAGS[locale], {
    style: 'percent',
    maximumFractionDigits: 2,
  }).format(decimal(fraction))
}

/** A calendar date `YYYY-MM-DD` as `DD.MM.YYYY` (both languages, as in the mails and PDFs). */
export function day(iso: string | null | undefined): string {
  if (!iso) return DASH
  const [year, month, date] = iso.slice(0, 10).split('-')
  return `${date}.${month}.${year}`
}

/** A calendar date in words: `czwartek, 24 grudnia`, `Thursday 24 December`. */
export function longDay(iso: string, locale: Locale): string {
  return new Intl.DateTimeFormat(TAGS[locale], { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' }).format(new Date(iso))
}

/** A moment (ISO with time zone) in local time: `DD.MM.YYYY HH:MM`. */
export function moment(iso: string | null | undefined): string {
  if (!iso) return DASH
  const at = new Date(iso)
  const two = (n: number) => String(n).padStart(2, '0')
  return `${two(at.getDate())}.${two(at.getMonth() + 1)}.${at.getFullYear()} ${two(at.getHours())}:${two(at.getMinutes())}`
}

/** Today in local time as `YYYY-MM-DD` (what the API expects in date fields). */
export function today(): string {
  return isoDate(new Date())
}

/** How long ago, in words of the language: `2 godz. temu`, `wczoraj`, `3 days ago`. */
export function ago(iso: string, locale: Locale, now = Date.now()): string {
  const minutes = Math.round((new Date(iso).getTime() - now) / 60000)
  const words = new Intl.RelativeTimeFormat(TAGS[locale], { numeric: 'auto', style: 'short' })
  if (Math.abs(minutes) < 60) return words.format(minutes, 'minute')
  const hours = Math.round(minutes / 60)
  if (Math.abs(hours) < 24) return words.format(hours, 'hour')
  return words.format(Math.round(hours / 24), 'day')
}

export function isoDate(at: Date): string {
  const two = (n: number) => String(n).padStart(2, '0')
  return `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}`
}
