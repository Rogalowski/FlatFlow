/** Month and weekday names for the calendar, charts and period form; weeks start on Monday. */
import type { Locale } from '@/i18n'

interface Names {
  months: string[]
  monthsShort: string[]
  /** Monday first. */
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
    weekdaysShort: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'],
  },
}

export function calendarNames(locale: Locale): Names {
  return NAMES[locale]
}
