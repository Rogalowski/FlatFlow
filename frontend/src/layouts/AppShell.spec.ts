import { beforeEach, describe, expect, it } from 'vitest'

import AppShell from '@/layouts/AppShell.vue'
import { useSessionStore } from '@/stores/session'
import { ME } from '@/test/fixtures'
import { freshPinia, mountApp } from '@/test/mount'
import { answers, requests } from '@/test/setup'

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

describe('the app shell', () => {
  it('asks an older account for the last name and phone, without blocking it (K9)', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [], phone: '' }
    const wrapper = await mountApp(AppShell, {}, pinia)
    expect(wrapper.text()).toContain('Uzupełnij nazwisko i numer telefonu')

    session.me = { ...ME, apartments: [] }
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).not.toContain('Uzupełnij nazwisko i numer telefonu')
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
})
