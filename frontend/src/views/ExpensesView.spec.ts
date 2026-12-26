import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { useOverlayStore } from '@/stores/overlays'
import { ME, signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'
import ExpensesView from '@/views/ExpensesView.vue'

const MILK: Schemas['ExpenseOut'] = {
  id: 9,
  paid_by_id: ME.id,
  paid_by_name: 'Ola',
  paid_by_color: '#2563EB',
  expense_date: '2026-12-03',
  billing_year: 2026,
  amount: '12.50',
  description: 'Mleko',
  entry_type: 'PURCHASE',
  created_by_id: ME.id,
  created_at: '2026-12-03T10:00:00Z',
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
  answers.set('GET /api/apartments/1/expenses/summary/', {
    billing_year: 2026,
    closed: false,
    total: '12.50',
    next_user_id: ME.id,
    residents: [{ user_id: ME.id, display_name: 'Ola', color_hex: '#2563EB', total: '12.50', is_next: true }],
  })
  answers.set('GET /api/apartments/1/expenses/', [MILK])
  answers.set('DELETE /api/apartments/1/expenses/9/', undefined)
})

const deletes = () => requests.filter((r) => r.method === 'DELETE')

describe('deleting a purchase', () => {
  it('names the purchase, its amount and date, and deletes only after "yes", once', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(ExpensesView, {}, pinia)
    await settle()
    const remove = wrapper.find('button[aria-label="Usuń"]')
    await remove.trigger('click')
    const overlays = useOverlayStore(pinia)
    expect(overlays.question?.message.replace(/\u00a0/g, ' ')).toBe('Usunąć Mleko (12,50 zł, 03.12.2026)?')
    overlays.answer(false)
    await settle()
    expect(deletes()).toEqual([])

    await remove.trigger('click')
    overlays.answer(true)
    await remove.trigger('click')
    overlays.answer(true)
    await settle()
    expect(deletes()).toHaveLength(1)
  })
})

describe('closing the year', () => {
  const BUTTON = 'Zamknij rok i przenieś różnice do 2027'
  const NOTE = 'Rok zamyka się sam 6 stycznia 2027 rano'
  afterEach(() => {
    vi.useRealTimers()
  })

  async function open(now: Date, closed = false, owner = true, shown = 2026) {
    vi.useFakeTimers({ now, toFake: ['Date'] })
    answers.set('GET /api/apartments/1/expenses/summary/', {
      billing_year: 2026, closed, total: '27.00', next_user_id: 9,
      residents: [
        { user_id: ME.id, display_name: 'Ola', color_hex: '#2563EB', total: '14.50', is_next: false },
        { user_id: 9, display_name: 'Jan', color_hex: '#1B4332', total: '12.50', is_next: true },
      ],
    })
    const pinia = freshPinia()
    signIn(pinia, owner)
    const wrapper = await mountApp(ExpensesView, {}, pinia)
    await settle()
    const select = wrapper.find('select')
    if (now.getFullYear() !== shown) await select.setValue(String(shown))
    await settle()
    return wrapper.text().replace(/\u00a0/g, ' ')
  }

  it('waits until the year is over: before, only a note that it closes by itself', async () => {
    const text = await open(new Date(2026, 11, 31, 23, 59))
    expect(text).toContain(NOTE)
    expect(text).not.toContain(BUTTON)
    expect(await open(new Date(2026, 10, 30, 12))).not.toContain(NOTE)
  })

  it('is there from 1 January, for those who may, until the year is closed', async () => {
    const first = await open(new Date(2027, 0, 1, 0, 1))
    expect(first).toContain(BUTTON)
    expect(first).toContain(NOTE)
    expect(await open(new Date(2027, 0, 1, 0, 1), false, false)).not.toContain(BUTTON)
    // Not closed by itself (the server was off in January): by hand, without the note
    const later = await open(new Date(2027, 1, 1, 12))
    expect(later).toContain(BUTTON)
    expect(later).not.toContain(NOTE)
    const done = await open(new Date(2027, 0, 6, 12), true)
    expect(done).toContain('Rok 2026 jest zamknięty, a różnice przeszły na 2027.')
    expect(done).not.toContain(BUTTON)
  })

  it('until 6 January the new year says that its queue is not complete', async () => {
    const note = 'Kolejka nie uwzględnia jeszcze różnic z 2026'
    expect(await open(new Date(2027, 0, 5, 12), false, false, 2027)).toContain(note)
    expect(await open(new Date(2027, 0, 6, 12), false, false, 2027)).not.toContain(note)
    answers.set('GET /api/apartments/1/expenses/', [{ ...MILK, entry_type: 'YEAR_ROLLOVER' }])
    expect(await open(new Date(2027, 0, 2, 12), false, false, 2027)).not.toContain(note)
  })
})
