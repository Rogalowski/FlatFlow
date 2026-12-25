import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { answers, requests } from '@/test/setup'

const SEND = 'POST /api/send'

/** A fresh module: a page just opened. */
async function page(id: string, referrer = '') {
  document.head.innerHTML = id && `<meta name="umami-website" content="${id}">`
  document.title = 'Zaloguj się · Mieszkownik'
  vi.spyOn(document, 'referrer', 'get').mockReturnValue(referrer)
  vi.resetModules()
  return (await import('@/lib/visits')).countVisit
}

const sent = () => requests.map((request) => request.body as { type: string; payload: Record<string, string> })

describe('visits (G13 of stage 16)', () => {
  beforeEach(() => {
    requests.length = 0
    answers.set(SEND, {})
  })
  afterEach(() => {
    answers.delete(SEND)
    vi.restoreAllMocks()
    document.head.innerHTML = ''
  })

  it('tells Umami the page and the site before it, without their queries', async () => {
    const countVisit = await page('site-id', 'https://www.google.com/search?q=private')
    countVisit('/login')
    countVisit('/signup')
    await vi.waitFor(() => expect(requests).toHaveLength(2))
    const [first, second] = sent()
    expect(first).toEqual({
      type: 'event',
      payload: {
        website: 'site-id',
        url: '/login',
        title: 'Zaloguj się · Mieszkownik',
        referrer: 'https://www.google.com',
        hostname: 'localhost',
        language: navigator.language,
        screen: '1024x768',
      },
    })
    expect([second!.payload.url, second!.payload.referrer]).toEqual(['/signup', '/'])
  })

  it('never tells which of our own pages was before', async () => {
    const countVisit = await page('site-id', `${window.location.origin}/auth/magic?token=secret`)
    countVisit('/')
    await vi.waitFor(() => expect(requests).toHaveLength(1))
    expect(sent()[0]!.payload.referrer).toBe('/')
    expect(JSON.stringify(sent())).not.toContain('secret')
  })

  it('sends nothing without the id of the site or against the wish of the browser', async () => {
    ;(await page(''))('/login')
    const countVisit = await page('site-id')
    for (const [wish, value] of [['doNotTrack', '1'], ['globalPrivacyControl', true]] as const) {
      Object.defineProperty(navigator, wish, { value, configurable: true })
      countVisit('/login')
      Reflect.deleteProperty(navigator, wish)
    }
    await new Promise((resolve) => setTimeout(resolve))
    expect(requests).toEqual([])
  })

  it('a blocked request does not bother anybody', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('blocked'))
    const countVisit = await page('site-id')
    expect(() => countVisit('/login')).not.toThrow()
  })
})
