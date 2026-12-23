import type { VueWrapper } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import AccountDialog from '@/components/AccountDialog.vue'
import DemoBanner from '@/components/DemoBanner.vue'
import { i18n } from '@/i18n'
import AppShell from '@/layouts/AppShell.vue'
import { router } from '@/router'
import { leaveToLogin } from '@/session-end'
import { useOverlayStore } from '@/stores/overlays'
import { useSessionStore } from '@/stores/session'
import { ME, membership } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import DemoView from '@/views/DemoView.vue'
import LoginView from '@/views/LoginView.vue'

vi.mock('@/session-end', () => ({ leaveToLogin: vi.fn() }))

const CONFIG = { app_name: 'Mieszkownik', allow_public_signup: false, allow_demo: true, languages: ['pl', 'en'], donate_url: '' }
const VISITOR = { ...ME, demo_until: '2026-12-24T11:30:00Z', apartments: [membership({ is_owner: true })] }

/** A pinia with the public config, and the visitor of the demo or a real user (or nobody) logged in. */
function as(me: typeof ME | null, config = CONFIG) {
  const pinia = freshPinia()
  const session = useSessionStore(pinia)
  session.config = config
  session.me = me
  session.apartmentId = 1
  session.loaded = true
  return { pinia, session }
}

/** The last button of the page; the first ones switch the language. */
const startButton = (wrapper: VueWrapper) => wrapper.findAll('button').at(-1)!

beforeEach(() => {
  answers.clear()
  requests.length = 0
  vi.mocked(leaveToLogin).mockClear()
})

describe('the public demo (stage 14)', () => {
  it('is made by the button, in the language of the page, and opens the app', async () => {
    const { pinia, session } = as(null)
    answers.set('POST /api/auth/demo/', VISITOR)
    const wrapper = await mountApp(DemoView, {}, pinia, '/demo')
    await settle()
    expect(requests).toEqual([])
    i18n.global.locale.value = 'en'
    await startButton(wrapper).trigger('click')
    await settle()
    expect(requests.map((r) => [r.path, r.body])).toEqual([['/api/auth/demo/', { language: 'en' }]])
    expect(session.isDemo).toBe(true)
    expect(wrapper.vm.$route.name).toBe('home')
    i18n.global.locale.value = 'pl'
  })

  it('says why there is no copy, and lets one try again', async () => {
    const { pinia } = as(null)
    answers.set('POST /api/auth/demo/', new Reply(429, { code: 'demo_full', detail: '' }))
    const wrapper = await mountApp(DemoView, {}, pinia, '/demo')
    await startButton(wrapper).trigger('click')
    await settle()
    expect(wrapper.text()).toContain('Za dużo osób ogląda teraz demo')
    expect(startButton(wrapper).attributes('disabled')).toBeUndefined()
  })

  it('is offered at the login page only when the server has it', async () => {
    for (const allow_demo of [true, false]) {
      const { pinia } = as(null, { ...CONFIG, allow_demo })
      const wrapper = await mountApp(LoginView, {}, pinia, '/login?reason=demo')
      expect(wrapper.find('a[href="/demo"]').exists()).toBe(allow_demo)
      expect(wrapper.text()).toContain('Demo się skończyło')
    }
  })

  it('has a page only when it is on and nobody is logged in', async () => {
    const at = async (path: string) => {
      await router.push(path)
      return router.currentRoute.value.name
    }
    as(null)
    expect(await at('/demo')).toBe('demo')
    as(null, { ...CONFIG, allow_demo: false })
    expect(await at('/demo?again')).toBe('login')
  })

  it('shows its end on every page, and deletes the copy only after a confirmation', async () => {
    const { pinia } = as(VISITOR)
    answers.set('POST /api/auth/logout/', undefined)
    const wrapper = await mountApp(AppShell, {}, pinia, '/apartments/1/dashboard')
    const banner = wrapper.getComponent(DemoBanner)
    expect(banner.text()).toContain('Demo do 24.12.2026')
    expect(wrapper.text()).not.toContain('Wyloguj')
    await banner.get('button').trigger('click')
    await settle()
    expect(requests.some((r) => r.path === '/api/auth/logout/')).toBe(false)
    useOverlayStore(pinia).answer(true)
    await settle()
    expect(requests.some((r) => r.path === '/api/auth/logout/')).toBe(true)
    expect(leaveToLogin).toHaveBeenCalledExactlyOnceWith('demo')
  })

  it('logs a real user out at once, without a word about the demo', async () => {
    const { pinia } = as(ME)
    answers.set('POST /api/auth/logout/', undefined)
    const wrapper = await mountApp(AppShell, {}, pinia, '/apartments/1/dashboard')
    expect(wrapper.findComponent(DemoBanner).exists()).toBe(false)
    await wrapper.findAll('aside button').find((b) => b.text() === 'Wyloguj')!.trigger('click')
    await settle()
    expect(leaveToLogin).toHaveBeenCalledExactlyOnceWith('logout')
  })

  it('has no message channels and no account to delete', async () => {
    for (const me of [VISITOR, ME]) {
      const { pinia } = as(me)
      const wrapper = await mountApp(AccountDialog, { props: { visible: true } }, pinia)
      await settle()
      expect(wrapper.text().includes('są tylko na prawdziwym koncie')).toBe(me === VISITOR)
      expect(requests.some((r) => r.path.startsWith('/api/notifications/'))).toBe(me === ME)
      requests.length = 0
    }
  })

  it('says that a real address is not kept', async () => {
    for (const me of [VISITOR, { ...VISITOR, demo_until: null }]) {
      const { pinia } = as(me)
      const { default: TenancyDialog } = await import('@/views/settings/TenancyDialog.vue')
      const wrapper = await mountApp(TenancyDialog, { props: { visible: true, mode: 'create', tenancy: null, rooms: [] } }, pinia)
      await wrapper.get('input[type="email"]').setValue('ktos@example.com')
      expect(wrapper.text().includes('Demo nie wysyła zaproszeń')).toBe(me === VISITOR)
    }
  })
})
