import { beforeEach, describe, expect, it, vi } from 'vitest'

import GoogleButton from '@/components/GoogleButton.vue'
import { goTo } from '@/lib/leave'
import { pendingLogin, rememberLogin } from '@/lib/pending-login'
import { useSessionStore } from '@/stores/session'
import { CONFIG, ME } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import GoogleView from '@/views/GoogleView.vue'
import LoginView from '@/views/LoginView.vue'
import SignupView from '@/views/SignupView.vue'

vi.mock('@/lib/leave', () => ({ goTo: vi.fn() }))

const BACK = '/auth/google?state=s1&code=4%2Fc1&scope=email'

/** Nobody logged in, on a server with or without the keys of Google. */
function guest(config = { ...CONFIG, google_login: true, allow_public_signup: true }) {
  const pinia = freshPinia()
  const session = useSessionStore(pinia)
  session.config = config
  session.loaded = true
  return { pinia, session }
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
  localStorage.clear()
  vi.mocked(goTo).mockClear()
})

describe('the button (stage 16)', () => {
  it('is on the login and the sign-up page only when the server has the keys', async () => {
    for (const google_login of [true, false]) {
      for (const page of [LoginView, SignupView]) {
        const { pinia } = guest({ ...CONFIG, google_login, allow_public_signup: true })
        const wrapper = await mountApp(page, {}, pinia)
        expect(wrapper.text().includes('Kontynuuj z Google')).toBe(google_login)
      }
    }
  })

  it('goes to the address the server gives, and says when there is none', async () => {
    const { pinia } = guest()
    const wrapper = await mountApp(GoogleButton, {}, pinia)
    answers.set('POST /api/auth/google/start/', new Reply(429, { code: 'rate_limited', detail: '' }))
    await wrapper.get('button').trigger('click')
    await settle()
    expect(wrapper.get('[role="alert"]').text()).toContain('Za dużo prób')
    expect(goTo).not.toHaveBeenCalled()

    answers.set('POST /api/auth/google/start/', { url: 'https://accounts.google.com/o/oauth2/v2/auth?x=1' })
    await wrapper.get('button').trigger('click')
    await settle()
    expect(goTo).toHaveBeenCalledWith('https://accounts.google.com/o/oauth2/v2/auth?x=1')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    // Back from Google with the browser's button: the kept page can be used again
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
    window.dispatchEvent(new Event('pageshow'))
    await settle()
    expect(wrapper.get('button').attributes('disabled')).toBeUndefined()
  })
})

describe('the way back from Google', () => {
  it('opens an account that exists', async () => {
    const { pinia, session } = guest()
    rememberLogin('ola@example.com', 'x'.repeat(36))
    answers.set('POST /api/auth/google/', { me: ME, new: null })
    const wrapper = await mountApp(GoogleView, {}, pinia, BACK)
    await settle()
    expect(requests.map((r) => [r.path, r.body])).toEqual([['/api/auth/google/', { code: '4/c1', state: 's1' }]])
    expect(session.me?.email).toBe('ola@example.com')
    expect(pendingLogin()).toBeNull()
    expect(wrapper.vm.$route.name).toBe('home')
  })

  it('asks a new person for the name before the account is made', async () => {
    const { pinia, session } = guest()
    answers.set('POST /api/auth/google/', { me: null, new: { email: 'ola@gmail.com', ticket: 't1' } })
    answers.set('POST /api/auth/google/signup/', ME)
    const wrapper = await mountApp(GoogleView, {}, pinia, BACK)
    await settle()
    expect(wrapper.text()).toContain('Nie ma jeszcze konta z adresem ola@gmail.com.')
    expect(session.me).toBeNull()
    await wrapper.get('input').setValue(' Ola ')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)).toMatchObject({
      path: '/api/auth/google/signup/',
      body: { ticket: 't1', display_name: 'Ola', preferred_language: 'pl' },
    })
    expect(wrapper.vm.$route.name).toBe('home')
  })

  it.each([true, false])('says why it did not work and leads to the mail (sign-up: %s)', async (allow_public_signup) => {
    const { pinia } = guest({ ...CONFIG, google_login: true, allow_public_signup })
    answers.set('POST /api/auth/google/', new Reply(403, { code: 'google_unconfirmed', detail: '' }))
    const wrapper = await mountApp(GoogleView, {}, pinia, BACK)
    await settle()
    expect(wrapper.get('[role="alert"]').text()).toContain('Z innym adresem użyj linku lub kodu z e-maila.')
    expect(wrapper.find('form').exists()).toBe(false)
    expect(wrapper.find('a[href="/login"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/signup"]').exists()).toBe(allow_public_signup)
  })

  it('asks the server nothing after a refusal at Google or without a code', async () => {
    const { pinia } = guest()
    const refused = await mountApp(GoogleView, {}, pinia, '/auth/google?error=access_denied&state=s1')
    await settle()
    expect(refused.vm.$route.name).toBe('login')
    const empty = await mountApp(GoogleView, {}, pinia, '/auth/google')
    await settle()
    expect(empty.get('[role="alert"]').text()).toContain('Nie udało się zalogować przez Google.')
    expect(requests).toEqual([])
  })
})
