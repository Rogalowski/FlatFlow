import { beforeEach, describe, expect, it } from 'vitest'

import AppShell from '@/layouts/AppShell.vue'
import { useSessionStore } from '@/stores/session'
import { CONFIG, ME, membership, signIn } from '@/test/fixtures'
import { freshPinia, mountApp } from '@/test/mount'
import { answers, requests } from '@/test/setup'

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

describe('the app shell', () => {
  it('asks a tenant of a rental for the last name and phone, nobody else (K9, D6)', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    const wrapper = await mountApp(AppShell, {}, pinia)
    const asked = async (phone: string, fields: Parameters<typeof membership>[0]) => {
      session.me = { ...ME, phone, apartments: [membership(fields)] }
      await wrapper.vm.$nextTick()
      return wrapper.text().includes('Uzupełnij nazwisko i numer telefonu')
    }
    expect(await asked('', {})).toBe(true)
    expect(await asked(ME.phone, {})).toBe(false)
    expect(await asked('', { is_owner: true })).toBe(false)
    expect(await asked('', { kind: 'FAMILY' })).toBe(false)
    expect(await asked('', { kind: 'SHARED' })).toBe(false)
  })

  it('shows only the sections of the modules in use, and fills the bar of a phone with them', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'FAMILY', modules: ['EXPENSES', 'MAINTENANCE'] })
    const wrapper = await mountApp(AppShell, {}, pinia, '/apartments/1/dashboard')
    const [side, bar] = wrapper.findAll('nav')
    expect(side!.findAll('a').map((a) => a.text())).toEqual(['Pulpit', 'Zakupy', 'Serwis', 'Raporty', 'Ustawienia'])
    expect(bar!.findAll('a').map((a) => a.text())).toEqual(['Pulpit', 'Zakupy', 'Serwis'])
    await bar!.get('button[aria-haspopup="menu"]').trigger('click')
    expect(bar!.findAll('li').map((li) => li.text())).toEqual(['Raporty', 'Ustawienia', 'Moje konto', 'Kontakt', 'Zainstaluj aplikację', 'Ciemny motyw', 'Wyloguj'])
  })

  it('switches the dark theme from the side bar and keeps the choice on the device', async () => {
    const wrapper = await mountApp(AppShell, {}, freshPinia())
    const entry = (label: string) => wrapper.findAll('aside button').find((b) => b.text() === label)!
    await entry('Ciemny motyw').trigger('click')
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(localStorage.getItem('mieszkownik.theme')).toBe('dark')
    await entry('Jasny motyw').trigger('click')
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(localStorage.getItem('mieszkownik.theme')).toBe('light')
  })

  it('offers a new apartment in the "More" menu of a phone, only to who may create one', async () => {
    for (const allowed of [true, false]) {
      const pinia = freshPinia()
      const session = useSessionStore(pinia)
      session.me = { ...ME, apartments: [], can_create_apartment: allowed }
      session.apartmentId = 1
      const wrapper = await mountApp(AppShell, {}, pinia)
      await wrapper.get('nav button[aria-haspopup="menu"]').trigger('click')
      expect(wrapper.findAll('nav li').some((li) => li.text() === 'Nowe mieszkanie')).toBe(allowed)
    }
  })

  it('opens the contact form from the side bar', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(AppShell, {}, pinia)
    expect(wrapper.find('dialog textarea').exists()).toBe(false)
    await wrapper.findAll('aside button').find((b) => b.text() === 'Kontakt')!.trigger('click')
    expect(wrapper.find('dialog textarea').exists()).toBe(true)
  })

  it('links to the donation page only when the server has one', async () => {
    for (const donate_url of ['', 'https://buycoffee.to/mieszkownik']) {
      const pinia = freshPinia()
      const session = useSessionStore(pinia)
      session.me = ME
      session.config = { ...CONFIG, donate_url }
      const link = (await mountApp(AppShell, {}, pinia)).find('aside a[target="_blank"]')
      expect(link.exists()).toBe(donate_url !== '')
      if (donate_url) expect([link.attributes('href'), link.attributes('rel')]).toEqual([donate_url, 'noopener noreferrer'])
    }
  })
})
