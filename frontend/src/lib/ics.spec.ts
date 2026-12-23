import { describe, expect, it } from 'vitest'

import { readIcs } from '@/lib/ics'

const file = (...events: string[]) =>
  ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//test//PL', ...events.flatMap((e) => ['BEGIN:VEVENT', ...e.split('\n'), 'END:VEVENT']), 'END:VCALENDAR'].join('\r\n')
const read = (...events: string[]) => readIcs(file(...events), '2026-12-23', '2027-12-31')

describe('a calendar file', () => {
  it('gives the coming days of every name, each once and in order', async () => {
    const groups = await read(
      'UID:1\nSUMMARY:Papier\nDTSTART;VALUE=DATE:20270114',
      'UID:2\nSUMMARY:Papier\nDTSTART;VALUE=DATE:20261224',
      'UID:3\nSUMMARY: Papier \nDTSTART;VALUE=DATE:20261224',
      'UID:4\nSUMMARY:Papier\nDTSTART;VALUE=DATE:20261201',
      'UID:5\nSUMMARY:Bio\nDTSTART;VALUE=DATE:20280101',
      'UID:6\nSUMMARY:Szkło\nSTATUS:CANCELLED\nDTSTART;VALUE=DATE:20270105',
      'UID:7\nDTSTART;VALUE=DATE:20270105',
    )
    expect(groups).toEqual([{ name: 'Papier', dates: ['2026-12-24', '2027-01-14'] }])
  })

  it('unfolds a rule with a skipped day and a moved one', async () => {
    const groups = await read(
      'UID:1\nSUMMARY:Zmieszane\nDTSTART;VALUE=DATE:20261211\nRRULE:FREQ=WEEKLY;INTERVAL=2;UNTIL=20270219\nEXDATE;VALUE=DATE:20270205',
      'UID:1\nSUMMARY:Zmieszane\nRECURRENCE-ID;VALUE=DATE:20270108\nDTSTART;VALUE=DATE:20270109',
    )
    expect(groups).toEqual([{ name: 'Zmieszane', dates: ['2026-12-25', '2027-01-09', '2027-01-22', '2027-02-19'] }])
  })

  it('keeps the change of one event away from the others of the same day', async () => {
    const groups = await read(
      'UID:1\nSUMMARY:Papier\nDTSTART;VALUE=DATE:20270104\nRRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3',
      'UID:1\nSUMMARY:Papier\nRECURRENCE-ID;VALUE=DATE:20270118\nDTSTART;VALUE=DATE:20270119',
      'UID:2\nSUMMARY:Szkło\nDTSTART;VALUE=DATE:20270104\nRRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3',
    )
    expect(groups).toEqual([
      { name: 'Papier', dates: ['2027-01-04', '2027-01-19', '2027-02-01'] },
      { name: 'Szkło', dates: ['2027-01-04', '2027-01-18', '2027-02-01'] },
    ])
  })

  it('leaves out one cancelled day of a rule', async () => {
    const groups = await read(
      'UID:1\nSUMMARY:Bio\nDTSTART;VALUE=DATE:20270104\nRRULE:FREQ=WEEKLY;INTERVAL=2;COUNT=3',
      'UID:1\nSUMMARY:Bio\nSTATUS:CANCELLED\nRECURRENCE-ID;VALUE=DATE:20270118\nDTSTART;VALUE=DATE:20270118',
    )
    expect(groups).toEqual([{ name: 'Bio', dates: ['2027-01-04', '2027-02-01'] }])
  })

  it('takes a list of days with the first one, and a rule that started years ago', async () => {
    const groups = await read(
      'UID:1\nSUMMARY:Popiół\nDTSTART;VALUE=DATE:20270104\nRDATE;VALUE=DATE:20270111,20270125',
      'UID:2\nSUMMARY:Zmieszane\nDTSTART;VALUE=DATE:20190101\nRRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;UNTIL=20270105',
    )
    expect(groups).toEqual([
      { name: 'Popiół', dates: ['2027-01-04', '2027-01-11', '2027-01-25'] },
      { name: 'Zmieszane', dates: ['2026-12-23', '2026-12-25', '2026-12-28', '2026-12-30', '2027-01-01', '2027-01-04'] },
    ])
  })

  it.each(['FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30', 'FREQ=SECONDLY', 'FREQ=DAILY;INTERVAL=7;BYDAY=TU', 'FREQ=WEEKLY;BYWEEKNO=53;BYMONTH=6', 'FREQ=DAILY;INTERVAL=99999999'])(
    'refuses a rule it could search for ever: %s',
    async (rule) => {
      await expect(read(`UID:1\nSUMMARY:Bio\nDTSTART;VALUE=DATE:20270104\nRRULE:${rule}`)).rejects.toThrow()
    },
  )

  it('gives up on a file with too many days instead of freezing', async () => {
    const rules = Array.from({ length: 300 }, (_, i) => `UID:${i}\nSUMMARY:Bio\nDTSTART;VALUE=DATE:20270104\nRRULE:FREQ=DAILY`)
    await expect(read(...rules)).rejects.toThrow()
  })

  it('stops a rule without an end at the last day', async () => {
    const [group] = await read('UID:1\nSUMMARY:Bio\nDTSTART;VALUE=DATE:20270104\nRRULE:FREQ=WEEKLY')
    expect([group!.dates.length, group!.dates.at(-1)]).toEqual([52, '2027-12-27'])
  })

  it('takes the day of a collection given with an hour', async () => {
    const [group] = await read('UID:1\nSUMMARY:Bio\nDTSTART;TZID=Europe/Warsaw:20270104T060000', 'UID:2\nSUMMARY:Bio\nDTSTART:20270111T060000Z')
    expect(group!.dates).toEqual(['2027-01-04', '2027-01-11'])
  })

  it('refuses what is not a calendar', async () => {
    await expect(readIcs('<html>404</html>', '2026-12-23', '2027-12-31')).rejects.toThrow()
  })
})
