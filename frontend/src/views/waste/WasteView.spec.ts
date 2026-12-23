import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Pickup } from '@/lib/waste'
import { useOverlayStore } from '@/stores/overlays'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import WasteView from '@/views/waste/WasteView.vue'

const URL = '/api/apartments/1/waste/'
const pickup = (id: number, date: string, fraction: Pickup['fraction'], label = ''): Pickup => ({ id, date, fraction, label })
const PICKUPS = [
  pickup(1, '2026-12-24', 'PAPER'),
  pickup(2, '2026-12-24', 'OTHER', 'Choinki'),
  pickup(3, '2026-12-30', 'BIO'),
  pickup(4, '2027-02-03', 'PAPER'),
]

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 11, 23, 12))
  answers.clear()
  requests.length = 0
  answers.set(`GET ${URL}`, PICKUPS)
  answers.set(`POST ${URL}`, (body: unknown) => {
    const { pickups } = body as { pickups: unknown[] }
    return new Reply(201, { added: pickups.length - 1, skipped: 1 })
  })
})
afterEach(() => vi.useRealTimers())

async function open(owner = true) {
  const pinia = freshPinia()
  signIn(pinia, owner)
  const wrapper = await mountApp(WasteView, {}, pinia, '/apartments/1/waste')
  await settle()
  const button = (label: string) => wrapper.findAll('button').find((b) => b.text().startsWith(label))
  return { wrapper, button, overlays: useOverlayStore(pinia) }
}
const sent = (method: string) => requests.filter((r) => r.method === method)

describe('the waste calendar', () => {
  it('leads with the next collection and lists the months; a resident only reads it', async () => {
    const { wrapper, button } = await open(false)
    const next = wrapper.get('[aria-labelledby="waste-next"]').text().replace(/\s+/g, ' ')
    expect(next).toContain('Jutro, czwartek, 24 grudnia')
    expect(next).toContain('Papier')
    expect(next).toContain('Choinki')
    expect(wrapper.findAll('section.card h2').map((h) => h.text())).toEqual(['grudzień 2026', 'luty 2027'])
    expect(button('Dodaj terminy')).toBeUndefined()
    expect(wrapper.find('section.card button').exists()).toBe(false)
    expect(wrapper.text()).not.toContain('Skąd wziąć terminy')
  })

  it('warns who runs the home when the calendar runs out', async () => {
    const warning = 'Ostatni termin w kalendarzu to'
    expect((await open()).wrapper.text()).not.toContain(warning)
    answers.set(`GET ${URL}`, PICKUPS.slice(0, 3))
    expect((await open()).wrapper.text()).toContain(`${warning} 30.12.2026`)
    expect((await open(false)).wrapper.text()).not.toContain(warning)
  })

  it('adds a timetable by a rule, with one day moved by hand', async () => {
    const { wrapper, button, overlays } = await open()
    await button('Dodaj terminy')!.trigger('click')
    await settle()
    const dialog = wrapper.findAll('dialog')[0]!
    const [kind, weeks] = dialog.findAll('select')
    await kind!.setValue('GLASS')
    const [first] = dialog.findAll('input[type="date"]')
    await first!.setValue('2027-01-06')
    await weeks!.setValue(4)
    const until = dialog.findAll('input[type="date"]')[1]!
    expect((until.element as HTMLInputElement).value).toBe('2027-12-31')
    await until.setValue('2027-03-31')
    // 6 January is a public holiday: the 7th instead
    await dialog.get('button[aria-label="Usuń 06.01.2027"]').trigger('click')
    await dialog.findAll('input[type="date"]')[2]!.setValue('2027-01-07')
    await dialog.findAll('button').find((b) => b.text() === 'Dodaj dzień')!.trigger('click')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(sent('POST')[0]!.body).toEqual({
      pickups: ['2027-01-07', '2027-02-03', '2027-03-03', '2027-03-31'].map((date) => ({ fraction: 'GLASS', label: '', date })),
    })
    expect(overlays.toasts.at(-1)?.text).toBe('Dodane terminy: 3. Były już w kalendarzu: 1')
    expect(sent('GET')).toHaveLength(2)
  })

  it('reads a calendar file here and sends only the dates of the ticked kinds, 200 at a time', async () => {
    const { wrapper, button } = await open()
    await button('Wczytaj plik .ics')!.trigger('click')
    await settle()
    const dialog = wrapper.findAll('dialog')[1]!
    const event = (uid: number, name: string, rule = '') =>
      `BEGIN:VEVENT\r\nUID:${uid}\r\nSUMMARY:${name}\r\nDTSTART;VALUE=DATE:20270104\r\n${rule}END:VEVENT\r\n`
    const text = `BEGIN:VCALENDAR\r\n${event(1, 'Papier i szkło', 'RRULE:FREQ=DAILY;COUNT=120\r\n')}${event(2, 'Choinki')}${event(3, 'Zebranie wspólnoty')}END:VCALENDAR`
    const input = dialog.get('input[type="file"]')
    Object.defineProperty(input.element, 'files', { value: [new File([text], 'odpady.ics')] })
    await input.trigger('change')
    await vi.waitFor(() => expect(dialog.findAll('fieldset')).toHaveLength(3))

    const [paper, , meeting] = dialog.findAll('fieldset')
    expect(paper!.text()).toContain('Terminy: 120, od 04.01.2027 do 03.05.2027')
    const ticked = paper!.findAll('input').filter((i) => (i.element as HTMLInputElement).checked)
    expect(ticked.map((i) => (i.element as HTMLInputElement).value)).toEqual(['PAPER', 'GLASS'])
    await meeting!.findAll('input').at(-1)!.setValue(false)
    expect(meeting!.text()).toContain('Pominięte')
    await dialog.get('form').trigger('submit')
    await settle()
    const batches = sent('POST').map((r) => (r.body as { pickups: Omit<Pickup, 'id'>[] }).pickups)
    expect(batches.map((b) => b.length)).toEqual([200, 41])
    expect(batches[1]!.at(-1)).toEqual({ fraction: 'OTHER', label: 'Choinki', date: '2027-01-04' })
  })

  it('says when the file is not a calendar', async () => {
    const { wrapper, button } = await open()
    await button('Wczytaj plik .ics')!.trigger('click')
    await settle()
    const dialog = wrapper.findAll('dialog')[1]!
    const input = dialog.get('input[type="file"]')
    Object.defineProperty(input.element, 'files', { value: [new File(['%PDF-1.7'], 'harmonogram.pdf')] })
    await input.trigger('change')
    await vi.waitFor(() => expect(dialog.text()).toContain('Nie udało się odczytać tego pliku jako kalendarza .ics.'))
  })

  it('moves one collection and clears a kind after a question', async () => {
    answers.set(`PATCH ${URL}1/`, new Reply(409, { code: 'pickup_exists', detail: '' }))
    answers.set(`DELETE ${URL}`, { removed: 2 })
    const { wrapper, button, overlays } = await open()
    await wrapper.findAll('section.card button')[0]!.trigger('click')
    await settle()
    const dialog = wrapper.findAll('dialog')[2]!
    await dialog.get('input[type="date"]').setValue('2027-02-03')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(sent('PATCH')[0]!.body).toEqual({ date: '2027-02-03' })
    expect(overlays.toasts.at(-1)?.text).toBe('Te śmieci są już w kalendarzu w tym dniu.')
    await button('Usuń wszystkie przyszłe terminy tego rodzaju (2)')!.trigger('click')
    expect(sent('DELETE')).toEqual([])
    overlays.answer(true)
    await settle()
    expect(sent('DELETE').map((r) => r.path)).toEqual([`${URL}?fraction=PAPER&label=`])
  })
})
