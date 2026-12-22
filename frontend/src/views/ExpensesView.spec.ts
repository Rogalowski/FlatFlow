import { beforeEach, describe, expect, it } from 'vitest'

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
