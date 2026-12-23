/** The waste calendar (stage 13): the kinds of waste, the dates of a repeated collection, the
 *  months of the list and saving many dates at once. */
import { api, call, type Schemas } from '@/api/client'
import { addDays } from '@/lib/dates'

export type Fraction = Schemas['WasteFraction']
export type Pickup = Schemas['PickupOut']
export type NewPickup = Schemas['PickupIn']

/** The colours of the bins in the Polish sorting system; the name is always next to the colour. */
export const FRACTIONS: Record<Fraction, string> = {
  MIXED: '#3F4845',
  PLASTIC: '#EAB308',
  PAPER: '#2563EB',
  GLASS: '#16A34A',
  BIO: '#8B5A2B',
  ASH: '#A8A29E',
  BULKY: '#0F766E',
  OTHER: '#7C6F9C',
}
export const FRACTION_LIST = Object.keys(FRACTIONS) as Fraction[]

/** The API takes this many dates at once. */
export const BATCH = 200
/** The furthest date the API takes, counted from today. */
const AHEAD = 730

export function lastDay(today: string): string {
  return addDays(today, AHEAD)
}

/** The first collection and then every `weeks` weeks until `until` (0: just the first one). At
 *  most one date more than a batch, so a mistyped year does not freeze the page. */
export function repeat(first: string, weeks: number, until: string): string[] {
  if (!first) return []
  const dates = [first]
  while (weeks > 0 && dates.length <= BATCH) {
    const next = addDays(first, dates.length * weeks * 7)
    if (next > until) break
    dates.push(next)
  }
  return dates
}

const WORDS: readonly [Fraction, RegExp][] = [
  ['MIXED', /zmiesz|resztk|niesegreg|mixed/i],
  ['PLASTIC', /plasti|tworzyw|metal/i],
  ['PAPER', /papier|makulat|paper/i],
  ['GLASS', /szk[łl]|glass/i],
  ['BIO', /\bbio|zielon|organic/i], // not "odbiór", "terminy odbioru",
  ['ASH', /popi[oó]|\bash\b/i],
  ['BULKY', /gabaryt|bulky/i],
]

/** What an event of a calendar file is about: "Papier, szkło" is two kinds, a name without a
 *  known word is `OTHER` (kept under its own name). */
export function guess(name: string): Fraction[] {
  const found = WORDS.filter(([, word]) => word.test(name)).map(([fraction]) => fraction)
  if (found.length) return found
  return /komunaln/i.test(name) ? ['MIXED'] : ['OTHER']
}

export interface Day<P> {
  date: string
  pickups: P[]
}

/** The list of the view: months (`YYYY-MM`) of days, in the order of the API (soonest first). */
export function byMonth<P extends { date: string }>(pickups: readonly P[]): { month: string; days: Day<P>[] }[] {
  const months: { month: string; days: Day<P>[] }[] = []
  for (const pickup of pickups) {
    const month = pickup.date.slice(0, 7)
    if (months.at(-1)?.month !== month) months.push({ month, days: [] })
    const { days } = months.at(-1)!
    if (days.at(-1)?.date !== pickup.date) days.push({ date: pickup.date, pickups: [] })
    days.at(-1)!.pickups.push(pickup)
  }
  return months
}

/** The i18n key of a near day (`waste.today`, `waste.tomorrow`), else `null`. */
export function nearKey(date: string, today: string): string | null {
  if (date === today) return 'waste.today'
  return date === addDays(today, 1) ? 'waste.tomorrow' : null
}

/** Save in batches; `done` hears about every batch, so a failure halfway is not a silent one. */
export async function addPickups(apartmentId: number, pickups: readonly NewPickup[], done: (added: number, skipped: number) => void): Promise<void> {
  for (let i = 0; i < pickups.length; i += BATCH) {
    const answer = await call(
      api.POST('/api/apartments/{apartment_id}/waste/', {
        params: { path: { apartment_id: apartmentId } },
        body: { pickups: pickups.slice(i, i + BATCH) },
      }),
    )
    done(answer.added, answer.skipped)
  }
}
