import { describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/client'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'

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
  ({ id, user_id: id, display_name: name, color_hex: '#2D6A4F', start_date: '2026-01-01', end_date: null }) as Schemas['TenancyOut']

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
    const wrapper = await mountApp(BookingDialog, { props: { monday: '2026-12-21', date: '2026-12-23', duties, visible: false } }, pinia)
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
