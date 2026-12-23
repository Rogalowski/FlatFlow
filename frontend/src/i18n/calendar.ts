/** Month and weekday names for the calendar, charts and period form. */
import type { Locale } from '@/i18n'

interface Names {
  months: string[]
  monthsShort: string[]
  /** Monday first. */
  weekdays: string[]
  weekdaysShort: string[]
}

const NAMES: Record<Locale, Names> = {
  pl: {
    months: [
      'styczeń',
      'luty',
      'marzec',
      'kwiecień',
      'maj',
      'czerwiec',
      'lipiec',
      'sierpień',
      'wrzesień',
      'październik',
      'listopad',
      'grudzień',
    ],
    monthsShort: ['sty', 'lut', 'mar', 'kwi', 'maj', 'cze', 'lip', 'sie', 'wrz', 'paź', 'lis', 'gru'],
    weekdays: ['poniedziałek', 'wtorek', 'środa', 'czwartek', 'piątek', 'sobota', 'niedziela'],
    weekdaysShort: ['pon', 'wt', 'śr', 'czw', 'pt', 'sob', 'nie'],
  },
  en: {
    months: [
      'January',
      'February',
      'March',
      'April',
      'May',
      'June',
      'July',
      'August',
      'September',
      'October',
      'November',
      'December',
    ],
    monthsShort: ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'],
    weekdays: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
    weekdaysShort: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  },
}

export function calendarNames(locale: Locale): Names {
  return NAMES[locale]
}

/** The short names of a week that starts on the given day (0 = Monday). */
export function weekdaysFrom(locale: Locale, startsOn: number): string[] {
  const names = NAMES[locale].weekdaysShort
  return [...names.slice(startsOn), ...names.slice(0, startsOn)]
}
