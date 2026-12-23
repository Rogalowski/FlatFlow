import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import AuditPanel from '@/components/AuditPanel.vue'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'

vi.stubGlobal(
  'IntersectionObserver',
  class {
    observe() {}
    unobserve() {}
    disconnect() {}
  },
)

const entry = (id: number, fields: Partial<Schemas['AuditOut']>): Schemas['AuditOut'] => ({
  id,
  module: 'EXPENSES',
  action: 'UPDATED',
  object_type: 'expenses.sharedexpense',
  object_id: 9,
  object_label: 'Mleko',
  changes: {},
  people: {},
  actor_id: 7,
  actor_name: 'Ola',
  actor_color: '#2563EB',
  created_at: '2026-12-20T10:00:00Z',
  ...fields,
})

beforeEach(() => {
  answers.clear()
  requests.length = 0
  answers.set('GET /api/apartments/1/audit/', {
    results: [
      entry(2, { action: 'DELETED', object_label: 'Chleb', changes: { amount: ['4.00', null], description: ['Chleb', null], expense_date: ['2026-12-02', null] } }),
      entry(1, { changes: { amount: ['12.50', '15.00'], paid_by_id: [7, 1] }, people: { '1': 'Jacek', '7': 'Ola' } }),
    ],
    next: null,
    previous: null,
  })
})

describe('the change history', () => {
  it('loads on the first unfold and shows who changed what from what to what', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(AuditPanel, { props: { module: 'EXPENSES' } }, pinia)
    await settle()
    expect(requests).toEqual([])

    await wrapper.find('button[aria-expanded="false"]').trigger('click')
    await settle()
    expect(requests.map((r) => r.path)).toEqual(['/api/apartments/1/audit/?module=EXPENSES&page_size=10'])
    const text = wrapper.text().replace(/\u00a0/g, ' ')
    expect(text).toContain('Usunięto Chleb')
    expect(text).toContain('Kwota: 4,00 zł')
    expect(text).toContain('Data: 02.12.2026')
    expect(text).not.toContain('Opis') // the same as the label
    expect(text).toContain('Zmieniono Mleko')
    expect(text).toContain('Kwota: 12,50 zł → 15,00 zł')
    expect(text).toContain('Kto zapłacił: Ola → Jacek')
    expect(text).not.toContain('Pokaż więcej')
  })

  it('asks for one item and one kind of change when given', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(AuditPanel, { props: { module: 'MAINTENANCE', objectId: 3, action: 'DONE' } }, pinia)
    await wrapper.find('button').trigger('click')
    await settle()
    expect(requests[0]!.path).toBe('/api/apartments/1/audit/?module=MAINTENANCE&page_size=10&object_id=3&action=DONE')
    expect(wrapper.get('li').text()).not.toContain('Mleko') // the item is in the title
  })
})
