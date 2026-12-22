import { beforeEach, describe, expect, it } from 'vitest'

import DeleteAccountPanel from '@/components/DeleteAccountPanel.vue'
import { useOverlayStore } from '@/stores/overlays'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

describe('deleting the account', () => {
  it('lists what has to happen first and offers nothing until then', async () => {
    answers.set('GET /api/auth/me/deletion/', { blockers: [{ code: 'account_owns_apartments', apartments: ['Na Krzywka'] }] })
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(DeleteAccountPanel, {}, pinia)
    await settle()
    expect(wrapper.text()).toContain('Najpierw przekaż swoje mieszkania innej osobie')
    expect(wrapper.text()).toContain('(Na Krzywka)')
    const button = wrapper.findAll('button').find((b) => b.text() === 'Usuń moje konto')!
    expect((button.element as HTMLButtonElement).disabled).toBe(true)
  })

  it('asks, then mails the confirmation link', async () => {
    answers.set('GET /api/auth/me/deletion/', { blockers: [] })
    answers.set('POST /api/auth/me/delete-request/', undefined)
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(DeleteAccountPanel, {}, pinia)
    await settle()
    await wrapper.findAll('button').find((b) => b.text() === 'Usuń moje konto')!.trigger('click')
    useOverlayStore(pinia).answer(true)
    await settle()
    expect(requests.some((r) => r.method === 'POST' && r.path === '/api/auth/me/delete-request/')).toBe(true)
    expect(wrapper.text()).toContain('Wysłaliśmy link na ola@example.com')
  })
})
