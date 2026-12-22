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
})
