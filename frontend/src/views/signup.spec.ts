import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useSessionStore } from '@/stores/session'
import { CONFIG } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import SignupView from '@/views/SignupView.vue'

type Options = Record<string, (value?: string) => unknown> & { sitekey: string }

/** What Cloudflare's script puts on the page; ``options`` holds the callbacks of the last widget. */
const page = window as Window & { turnstile?: unknown; onTurnstile?: () => void }
let options: Options
const cloudflare = {
  render: vi.fn((_box: HTMLElement, given: Options) => {
    options = given
    return 'w1'
  }),
  reset: vi.fn(),
  remove: vi.fn(),
}
const script = () => document.head.querySelector<HTMLScriptElement>('script[src*="challenges.cloudflare.com"]')

async function form(turnstile_site_key = 'site-key') {
  const pinia = freshPinia()
  const session = useSessionStore(pinia)
  session.config = { ...CONFIG, allow_public_signup: true, turnstile_site_key }
  session.loaded = true
  const wrapper = await mountApp(SignupView, {}, pinia)
  const [name, email] = wrapper.findAll('input')
  await name!.setValue('Ola')
  await email!.setValue('ola@example.com')
  return wrapper
}

const sent = () => requests.map((r) => (r.body as { captcha: string }).captcha)

beforeEach(() => {
  answers.clear()
  requests.length = 0
  localStorage.clear()
  vi.clearAllMocks()
})
afterEach(() => {
  delete page.turnstile
  script()?.remove()
  document.head.querySelector('meta[property="csp-nonce"]')?.remove()
})

describe('the check for robots at sign-up', () => {
  it('leaves Cloudflare alone when the server has no key', async () => {
    const wrapper = await form('')
    await wrapper.get('form').trigger('focusin')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(script()).toBeNull()
    expect(sent()).toEqual([''])
  })

  it('loads the script with the nonce of the page once somebody fills the form in', async () => {
    document.head.insertAdjacentHTML('beforeend', '<meta property="csp-nonce" nonce="n1">')
    const wrapper = await form()
    await settle()
    expect(script()).toBeNull()
    await wrapper.get('form').trigger('focusin')
    expect(script()?.nonce).toBe('n1')
    page.turnstile = cloudflare
    page.onTurnstile?.()
    await settle()
    expect(options.sitekey).toBe('site-key')
    wrapper.unmount()
    await settle()
    expect(cloudflare.remove).toHaveBeenCalledWith('w1')
  })

  it('waits for the token, uses it once and takes a new one after a refusal', async () => {
    page.turnstile = cloudflare
    const wrapper = await form()
    answers.set('POST /api/auth/signup/', new Reply(400, { code: 'captcha_failed', detail: '' }))
    await wrapper.get('form').trigger('submit') // nobody has touched a field: the browser filled it in
    await settle()
    expect(requests).toEqual([])
    options.callback!('t1')
    await settle()
    expect(sent()).toEqual(['t1'])
    expect(wrapper.get('[role="alert"]').text()).toContain('wyłącz na tej stronie blokowanie reklam')

    answers.set('POST /api/auth/signup/', undefined)
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(cloudflare.reset).toHaveBeenCalledWith('w1')
    expect(cloudflare.render).toHaveBeenCalledTimes(1)
    expect(requests).toHaveLength(1)
    options.callback!('t2')
    await settle()
    expect(sent()).toEqual(['t1', 't2'])
    expect(wrapper.text()).toContain('ola@example.com')
  })

  it('sends the newest token when the first one has expired', async () => {
    page.turnstile = cloudflare
    const wrapper = await form()
    await wrapper.get('form').trigger('focusin')
    await settle()
    options.callback!('t1')
    options['expired-callback']!()
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests).toEqual([])
    options.callback!('t2')
    await settle()
    expect(sent()).toEqual(['t2'])
  })

  it('tries again on sending when the script did not load at first', async () => {
    const wrapper = await form()
    await wrapper.get('form').trigger('focusin')
    script()!.dispatchEvent(new Event('error'))
    await settle()
    page.turnstile = cloudflare
    await wrapper.get('form').trigger('submit')
    await settle()
    options.callback!('t1')
    await settle()
    expect(sent()).toEqual(['t1'])
  })

  it.each(['error-callback', 'unsupported-callback'])('does not wait for ever after %s', async (callback) => {
    page.turnstile = cloudflare
    const wrapper = await form()
    await wrapper.get('form').trigger('submit')
    await settle()
    options[callback]!()
    await settle()
    expect(sent()).toEqual([''])
  })

  it('lets the server answer when Cloudflare is blocked, and tries again', async () => {
    const wrapper = await form()
    answers.set('POST /api/auth/signup/', new Reply(400, { code: 'captcha_failed', detail: '' }))
    await wrapper.get('form').trigger('submit')
    script()!.dispatchEvent(new Event('error'))
    await settle()
    expect(sent()).toEqual([''])
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    expect(script()).toBeNull()

    page.turnstile = cloudflare
    await wrapper.get('form').trigger('submit')
    await settle()
    options['error-callback']!()
    await settle()
    expect(sent()).toEqual(['', ''])
  })
})
