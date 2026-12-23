import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { useOverlayStore } from '@/stores/overlays'
import { ME, membership, signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'
import CleaningView from '@/views/cleaning/CleaningView.vue'

const person = (id: number, name: string) => ({ id, display_name: name, color_hex: '#2D6A4F' })
const kitchen: Schemas['AssignmentOut'] = {
  id: 5,
  schedule_slot_id: 1,
  week_start: '2026-12-21',
  duty_type_id: 1,
  duty_name: 'Kuchnia',
  color_hex: '#2D6A4F',
  assigned_date: null,
  users: [person(3, 'Kamil')],
  status: 'PENDING',
  completed_by_id: null,
  completed_at: null,
  note: '',
  booked_by_id: null,
}
const living = (id: number, name: string) =>
  ({ id, user_id: id, display_name: name, color_hex: '#2D6A4F', start_date: '2026-01-01', end_date: null, has_account: true }) as Schemas['TenancyOut']

describe('cleaning requests and bookings (stage 10)', () => {
  it('the owner hands an assigned person’s duty to someone else with a note', async () => {
    const pinia = freshPinia()
    signIn(pinia, true)
    answers.set('POST /api/cleaning-swaps/', {})
    const { default: SwapDialog } = await import('@/views/cleaning/SwapDialog.vue')
    const props = { assignment: kitchen, slots: [], tenancies: [living(3, 'Kamil'), living(8, 'Przemek')], owner: true, visible: false }
    const wrapper = await mountApp(SwapDialog, { props }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()
    expect(wrapper.text()).toContain('Od kogo')
    expect(wrapper.text()).not.toContain('W zamian')
    await wrapper.find('textarea').setValue('Kamil wyjeżdża')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(requests.find((r) => r.path === '/api/cleaning-swaps/')?.body).toEqual({
      source_assignment_id: 5,
      target_user_id: 8,
      target_assignment_id: null,
      from_user_id: 3,
      message: 'Kamil wyjeżdża',
    })
  })

  it('a resident books a day of the week for himself', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    answers.set('POST /api/apartments/1/cleaning-bookings/', {})
    const duties = [{ id: 1, name: 'Kuchnia', description: '', color_hex: '#2D6A4F', icon: '', is_default: true, sort_order: 0, is_active: true }]
    const { default: BookingDialog } = await import('@/views/cleaning/BookingDialog.vue')
    const wrapper = await mountApp(BookingDialog, { props: { start: '2026-12-21', date: '2026-12-23', duties, visible: false } }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(requests.find((r) => r.path === '/api/apartments/1/cleaning-bookings/')?.body).toEqual({
      week_start: '2026-12-21',
      duty_type_id: 1,
      assigned_date: '2026-12-23',
      note: '',
    })
  })
})

describe('the calendar', () => {
  const white = { ...kitchen, id: 6, color_hex: '#FFFFFF', users: [{ ...person(3, 'Kamil'), color_hex: '#FACC15' }, person(7, 'Ola')] }
  const slot = (week_start: string, week_end: string, assignments: Schemas['AssignmentOut'][]): Schemas['SlotOut'] =>
    ({ id: 1, week_start, week_end, iso_year: 2026, iso_week: 52, is_skipped: false, note: '', assignments })

  async function calendar(slots: Schemas['SlotOut'][], owner = true, week_starts_on = 0) {
    vi.useFakeTimers({ now: new Date(2026, 11, 23, 12), toFake: ['Date'] })
    const pinia = freshPinia()
    signIn(pinia, owner, { week_starts_on })
    answers.set('GET /api/apartments/1/cleaning-slots/', slots)
    answers.set('GET /api/apartments/1/cleaning-duties/', [])
    answers.set('GET /api/apartments/1/tenancies/', [])
    answers.set('GET /api/cleaning-swaps/', [])
    const wrapper = await mountApp(CleaningView, { attachTo: document.body }, pinia)
    await settle()
    return wrapper
  }

  afterEach(() => {
    vi.useRealTimers()
  })

  it('writes a name in a colour that reads on the colour of the person, whatever the duty has', async () => {
    const wrapper = await calendar([slot('2026-12-21', '2026-12-27', [white])])
    const [kamil, ola] = wrapper.findAll<HTMLElement>('[title="Kuchnia: Kamil, Ola"] .rounded-full').map((p) => [p.text(), p.element.style.color])
    expect(kamil).toEqual(['Kamil', 'rgb(0, 0, 0)'])
    expect(ola).toEqual(['Ola', 'rgb(255, 255, 255)'])
  })

  it('starts the weeks on the chosen day, and changes it after a question', async () => {
    const wrapper = await calendar([slot('2026-12-19', '2026-12-25', [kitchen])], true, 5)
    expect(wrapper.text()).toContain('sobniepon')
    expect(wrapper.text()).toContain('19.12.2026 – 25.12.2026')
    expect(requests.findLast((r) => r.path.includes('cleaning-slots'))?.path).toContain('date_from=2026-11-28')

    const select = wrapper.get<HTMLSelectElement>('select')
    expect(select.element.selectedOptions[0]!.text).toBe('sobota')
    await select.setValue(6)
    const overlays = useOverlayStore()
    expect(overlays.question?.message).toContain('niedziela')
    overlays.answer(false)
    await settle()
    expect(select.element.selectedOptions[0]!.text).toBe('sobota')
    expect(requests.some((r) => r.method === 'PUT')).toBe(false)

    answers.set('PUT /api/apartments/1/cleaning-week/', {})
    answers.set('GET /api/auth/me/', { ...ME, apartments: [membership({ is_owner: true, week_starts_on: 6 })] })
    await select.setValue(6)
    overlays.answer(true)
    await settle()
    expect(requests.find((r) => r.method === 'PUT')?.body).toEqual({ week_starts_on: 6 })
    expect(wrapper.text()).toContain('nieponwt')
  })

  it('offers the first day of the week only to those who run the rota', async () => {
    expect((await calendar([], false)).text()).not.toContain('Pierwszy dzień tygodnia')
  })
})
