/** Reading a calendar file (`.ics`) of a municipality in the browser: the file is never sent to
 *  the server. `ical.js` loads only when somebody opens such a file. */
import type ICAL from 'ical.js'

import { isoDate } from '@/lib/format'

export interface IcsGroup {
  /** The name of the event, e.g. `Papier`. */
  name: string
  /** Its days in the asked range, soonest first, each once. */
  dates: string[]
}

/** The days all the rules of a file may unfold to, past ones included: decades of a real calendar,
 *  and an answer within a second for a silly one. */
const MAX_STEPS = 20_000

type Ical = typeof ICAL

/** Rules in which `ical.js` may look for the next day for ever (inside one step, so no limit of
 *  steps helps). No timetable of waste needs them. */
function endless({ freq, interval, parts }: ICAL.Recur): boolean {
  const filters = Object.keys(parts).length
  if (interval > 1000 || !['DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY'].includes(freq)) return true
  if (freq === 'DAILY') return filters > 1 || (filters === 1 && interval > 1)
  return freq === 'WEEKLY' && 'BYWEEKNO' in parts
}

/** The calendar day of a moment: the one written in the file, except UTC, which is this place's. */
function dayOf(ical: Ical, at: ICAL.Time): string {
  return !at.isDate && at.zone === ical.Timezone.utcTimezone ? isoDate(at.toJSDate()) : at.toString().slice(0, 10)
}

const uidOf = (c: ICAL.Component) => String(c.getFirstPropertyValue('uid') ?? '')
const cancelled = (c: ICAL.Component) => c.getFirstPropertyValue('status') === 'CANCELLED'
const repeats = (c: ICAL.Component) => c.hasProperty('rrule') || c.hasProperty('rdate')

/** The events between `from` and `to` (both included), grouped by name. Throws when the text is
 *  not a calendar, or one that cannot be read in a reasonable time. */
export async function readIcs(text: string, from: string, to: string): Promise<IcsGroup[]> {
  const { default: ical } = await import('ical.js')
  let steps = 0

  function daysOf(component: ICAL.Component, changes: ICAL.Component[]): string[] {
    // The changes are always given: without them the library takes those of every event in the file
    const event = new ical.Event(component, { exceptions: changes })
    if (!repeats(component)) return [dayOf(ical, event.startDate)]
    if (component.getAllProperties('rrule').some((p) => endless(p.getFirstValue() as ICAL.Recur))) throw new Error('A rule out of reach')
    // A list of days alone (RDATE) comes without the day of the event itself
    const days = component.hasProperty('rrule') ? [] : [dayOf(ical, event.startDate)]
    const occurrences = event.iterator()
    for (let next = occurrences.next(); next && dayOf(ical, next) <= to; next = occurrences.next()) {
      if (++steps > MAX_STEPS) throw new Error('Too many days')
      // The details know a single occurrence moved to another day, or cancelled
      const { item, startDate } = event.getOccurrenceDetails(next)
      if (!cancelled(item.component)) days.push(dayOf(ical, startDate))
    }
    return days
  }

  const events = new ical.Component(ical.parse(text) as unknown[]).getAllSubcomponents('vevent').filter((c) => c.hasProperty('dtstart'))
  const changes = new Map<string, ICAL.Component[]>()
  for (const c of events) if (uidOf(c) && repeats(c) && !c.hasProperty('recurrence-id')) changes.set(uidOf(c), [])
  const single = events.filter((c) => {
    // A changed occurrence is read with the event it belongs to
    const known = c.hasProperty('recurrence-id') ? changes.get(uidOf(c)) : undefined
    known?.push(c)
    return !known
  })

  const groups = new Map<string, Set<string>>()
  for (const c of single) {
    const name = String(c.getFirstPropertyValue('summary') ?? '').trim()
    if (!name || cancelled(c)) continue
    for (const date of daysOf(c, changes.get(uidOf(c)) ?? [])) {
      if (date < from || date > to) continue
      if (!groups.has(name)) groups.set(name, new Set())
      groups.get(name)!.add(date)
    }
  }
  return [...groups].map(([name, dates]) => ({ name, dates: [...dates].sort() }))
}
