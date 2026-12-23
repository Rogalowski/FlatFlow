import { describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/client'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'

const stay = (id: number, name: string, fields: Partial<Schemas['TenancyOut']> = {}): Schemas['TenancyOut'] => ({
  id,
  room_id: 2,
  room_name: 'Pokój 2',
  user_id: 10 + id,
  display_name: name,
  color_hex: '#2D6A4F',
  email: `${name.toLowerCase()}@example.com`,
  last_name: 'Lis',
  phone: '+48600100200',
  role: 'TENANT',
  manages: [],
  has_account: true,
  invited: false,
  start_date: '2026-01-01',
  end_date: null,
  monthly_rent: null,
  status: 'ACTIVE',
  access_revoked: false,
  access_revoked_at: null,
  account_removed: false,
  ...fields,
})

describe('the residents panel (H7 of stage 10)', () => {
  it('shows the current people and the history, newest end first, with the contact data', async () => {
    const pinia = freshPinia()
    signIn(pinia, true)
    answers.set('GET /api/apartments/1/tenancies/', [
      stay(1, 'Ola'),
      stay(2, 'Kamil', { status: 'ARCHIVED', start_date: '2026-01-01', end_date: '2026-03-31', access_revoked: true }),
      stay(3, 'Mikołaj', { status: 'ARCHIVED', end_date: '2026-10-31', account_removed: true, email: null, last_name: null, phone: null, display_name: 'Mikołaj (usunięty użytkownik)' }),
    ])
    answers.set('GET /api/apartments/1/rooms/', [])
    const { default: TenanciesPanel } = await import('@/views/settings/TenanciesPanel.vue')
    const wrapper = await mountApp(TenanciesPanel, {}, pinia)
    await settle()
    const groups = wrapper.findAll('h3').map((h) => h.text())
    expect(groups).toEqual(['Obecni', 'Historia: zakończone pobyty'])
    const rows = wrapper.findAll('li').map((li) => li.text())
    expect(rows[0]).toContain('Ola Lis')
    expect(rows[1]).toContain('Mikołaj (usunięty użytkownik)')
    expect(rows[1]).toContain('konto usunięte')
    expect(rows[1]).not.toContain('@')
    expect(rows[2]).toContain('Kamil Lis')
    expect(rows[2]).toContain('3 mies.')
    expect(rows[2]).toContain('dostęp odcięty')
    expect(wrapper.find('a[href="tel:+48600100200"]').exists()).toBe(true)
    expect(wrapper.find('a[href="mailto:kamil@example.com"]').exists()).toBe(true)
  })

  it('marks who has not joined yet: to invite again, or to cut off once the stay is over', async () => {
    const pinia = freshPinia()
    signIn(pinia, true)
    const waiting = { has_account: false, invited: true }
    answers.set('GET /api/apartments/1/tenancies/', [
      stay(1, 'Ola', waiting),
      stay(2, 'Kamil', { ...waiting, status: 'ARCHIVED', end_date: '2026-03-31' }),
    ])
    answers.set('GET /api/apartments/1/rooms/', [])
    const { default: TenanciesPanel } = await import('@/views/settings/TenanciesPanel.vue')
    const wrapper = await mountApp(TenanciesPanel, {}, pinia)
    await settle()
    const rows = wrapper.findAll('li')
    expect(rows[0]!.text()).toContain('czeka na dołączenie')
    expect(rows[1]!.text()).toContain('bez konta')
    const actions = wrapper.findAllComponents({ name: 'UiMenu' }).map((m) => (m.props('items') as { label: string }[]).map((i) => i.label))
    expect(actions[0]).toContain('Wyślij zaproszenie')
    expect(actions[1]).toContain('Odetnij dostęp po rozliczeniu')
  })

  it('names the parts a co-manager runs, only those the apartment uses', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'SHARED', modules: ['BILLING', 'CLEANING', 'WASTE'] })
    answers.set('GET /api/apartments/1/tenancies/', [
      stay(1, 'Ola', { manages: ['CLEANING', 'MAINTENANCE', 'WASTE'] }),
      stay(2, 'Kamil', { manages: ['BILLING', 'CLEANING', 'WASTE'] }),
      stay(3, 'Jan', { manages: ['MAINTENANCE'] }),
    ])
    answers.set('GET /api/apartments/1/rooms/', [])
    const { default: TenanciesPanel } = await import('@/views/settings/TenanciesPanel.vue')
    const wrapper = await mountApp(TenanciesPanel, {}, pinia)
    await settle()
    const rows = wrapper.findAll('li').map((li) => li.text())
    expect(rows[0]).toContain('Współprowadzący: Sprzątanie, Wywóz śmieci')
    expect(rows[1]).toContain('Współprowadzący: wszystko poza ustawieniami')
    expect(rows[2]).not.toContain('Współprowadzący')
  })

  it('removes a person in one step: the end of the stay and the cut-off', async () => {
    const pinia = freshPinia()
    signIn(pinia, true)
    answers.set('POST /api/apartments/1/tenancies/1/remove/', stay(1, 'Ola', { status: 'ARCHIVED' }))
    const { default: TenancyDialog } = await import('@/views/settings/TenancyDialog.vue')
    const wrapper = await mountApp(TenancyDialog, { props: { mode: 'remove', tenancy: stay(1, 'Ola'), rooms: [], visible: false } }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()
    expect(wrapper.text()).toContain('z późniejszych dyżurów sprzątania osoba wypada')
    await wrapper.find('input[type="date"]').setValue('2026-12-20')
    await wrapper.find('form').trigger('submit')
    await settle()
    const sent = requests.find((r) => r.path === '/api/apartments/1/tenancies/1/remove/')
    expect(sent?.body).toEqual({ end_date: '2026-12-20', revoke_access: true })
  })
})
