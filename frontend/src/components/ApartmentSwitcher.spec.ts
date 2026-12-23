import { beforeEach, describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/client'
import ApartmentSwitcher from '@/components/ApartmentSwitcher.vue'
import { useSessionStore } from '@/stores/session'
import { ME, membership } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'

const CARDS: Schemas['ApartmentCardOut'][] = [
  {
    id: 1,
    name: 'Na Krzywka',
    address: 'ul. Krzywa 1',
    is_owner: false,
    kind: 'RENTAL',
    role: 'TENANT',
    theme_preset: 'FOREST_HOUSE',
    residents_count: 3,
    amount: '152.30',
    overdue: true,
    next_cleaning: { week_start: '2026-12-21', assigned_date: null, duty_name: 'Kuchnia' },
  },
  {
    id: 2,
    name: 'Loft',
    address: '',
    is_owner: true,
    kind: 'RENTAL',
    role: 'OWNER',
    theme_preset: 'LOFT',
    residents_count: 0,
    amount: '0.00',
    overdue: false,
    next_cleaning: null,
  },
]

async function mountSwitcher(answer: unknown = CARDS) {
  answers.set('GET /api/apartments/overview/', answer)
  const pinia = freshPinia()
  const session = useSessionStore(pinia)
  session.me = { ...ME, apartments: [membership(), membership({ id: 2, name: 'Loft', is_owner: true })] }
  session.apartmentId = 1
  const wrapper = await mountApp(ApartmentSwitcher, { attachTo: document.body }, pinia, '/apartments/1/dashboard')
  return wrapper
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

describe('the apartment switcher', () => {
  it('loads the numbers only when opened and shows them on the cards', async () => {
    const wrapper = await mountSwitcher()
    const trigger = wrapper.find('button')
    expect(trigger.text()).toContain('Na Krzywka')
    expect(trigger.attributes('aria-expanded')).toBe('false')
    expect(requests).toEqual([])

    await trigger.trigger('click')
    await settle()
    expect(trigger.attributes('aria-expanded')).toBe('true')
    expect(requests.map((r) => r.path)).toEqual(['/api/apartments/overview/'])
    const links = wrapper.findAll('a')
    expect(links.map((a) => a.attributes('href'))).toEqual(['/apartments/1/dashboard', '/apartments/2/dashboard'])
    expect(links[0]!.attributes('aria-current')).toBe('page')
    const first = links[0]!.text().replace(/\u00a0/g, ' ')
    expect(first).toContain('3 mieszkańców')
    expect(first).toContain('Do zapłaty: 152,30 zł')
    expect(first).toContain('Po terminie')
    expect(first).toContain('Sprzątanie: Kuchnia, 21.12.2026')
    expect(links[1]!.text()).toContain('Rozliczone')
    wrapper.unmount()
  })

  it('switches with the keyboard and closes on Esc, back on the button', async () => {
    const wrapper = await mountSwitcher()
    await wrapper.find('button').trigger('click')
    await settle()
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await settle()
    expect(wrapper.findAll('a')).toHaveLength(0)
    expect(document.activeElement).toBe(wrapper.find('button').element)
    wrapper.unmount()
  })

  it('falls back to the names when the numbers fail', async () => {
    const wrapper = await mountSwitcher(new Reply(500, { code: 'server_error', detail: 'x' }))
    await wrapper.find('button').trigger('click')
    await settle()
    const links = wrapper.findAll('a')
    expect(links.map((a) => a.text())).toEqual([expect.stringContaining('Na Krzywka'), expect.stringContaining('Loft')])
    expect(wrapper.text()).not.toContain('Rozliczone')
    wrapper.unmount()
  })
})
