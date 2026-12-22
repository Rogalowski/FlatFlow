import { beforeEach, describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/client'
import { useOverlayStore } from '@/stores/overlays'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'
import MaintenanceView from '@/views/MaintenanceView.vue'

const FILTER: Schemas['ItemOut'] = {
  id: 3,
  name: 'Filtr wody',
  last_done_date: '2026-09-01',
  interval_days: 90,
  vendor_info: '',
  purchase_url: '',
  notify_email_enabled: true,
  last_notified_at: null,
  next_due_date: '2026-11-30',
  days_left: -21,
  state: 'OVERDUE',
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
  answers.set('GET /api/apartments/1/maintenance/', [FILTER])
  answers.set('POST /api/apartments/1/maintenance/3/mark-done/', FILTER)
})

const markDone = () => requests.filter((r) => r.method === 'POST' && r.path.endsWith('/mark-done/'))

describe('"done today" in maintenance', () => {
  it('asks first with the item and the date, and sends nothing on "no"', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(MaintenanceView, {}, pinia)
    await settle()
    await wrapper.findAll('button').find((b) => b.text() === 'Wykonano dziś')!.trigger('click')
    const overlays = useOverlayStore(pinia)
    expect(overlays.question?.message).toMatch(/^Oznaczyć Filtr wody jako wykonane dziś \(\d{2}\.\d{2}\.\d{4}\)\?$/)
    overlays.answer(false)
    await settle()
    expect(markDone()).toEqual([])
  })

  it('sends one request even when "yes" comes twice', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(MaintenanceView, {}, pinia)
    await settle()
    const button = wrapper.findAll('button').find((b) => b.text() === 'Wykonano dziś')!
    const overlays = useOverlayStore(pinia)
    await button.trigger('click')
    overlays.answer(true)
    await button.trigger('click')
    overlays.answer(true)
    await settle()
    expect(markDone()).toHaveLength(1)
  })
})
