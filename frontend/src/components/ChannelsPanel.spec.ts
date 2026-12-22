import { beforeEach, describe, expect, it, vi } from 'vitest'

import ChannelsPanel from '@/components/ChannelsPanel.vue'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'

const ALL = ['BILLS', 'EXPENSES', 'CLEANING', 'MAINTENANCE', 'ACCOUNT']
const state = (fields: Record<string, unknown> = {}) => ({
  email_categories: ALL,
  telegram_categories: ALL,
  whatsapp_categories: ALL,
  telegram_available: true,
  telegram_connected: false,
  whatsapp_available: true,
  whatsapp_connected: false,
  whatsapp_hint: '',
  ...fields,
})

beforeEach(() => {
  answers.clear()
  requests.length = 0
  answers.set('GET /api/notifications/settings/', state())
  answers.set('PATCH /api/notifications/settings/', (body: unknown) => state(body as Record<string, unknown>))
})

describe('the channels of a user', () => {
  it('turns one category off for e-mail at once', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(ChannelsPanel, {}, pinia)
    await settle()
    const cleaning = wrapper.find('input[aria-label="Sprzątanie i zamiany: E-mail"]')
    expect((cleaning.element as HTMLInputElement).checked).toBe(true)
    await cleaning.setValue(false)
    await settle()
    const sent = requests.find((r) => r.method === 'PATCH')!.body as { email_categories: string[] }
    expect(sent.email_categories).toEqual(['BILLS', 'EXPENSES', 'MAINTENANCE', 'ACCOUNT'])
    expect((wrapper.find('input[aria-label="Sprzątanie i zamiany: E-mail"]').element as HTMLInputElement).checked).toBe(false)
    expect(wrapper.find('input[aria-label="Sprzątanie i zamiany: Telegram"]').exists()).toBe(false)
  })

  it('connects Telegram through the bot link, then shows its column', async () => {
    const open = vi.fn()
    vi.stubGlobal('open', open)
    answers.set('POST /api/notifications/telegram/link/', { url: 'https://t.me/FlatFlowBot?start=abc' })
    answers.set('POST /api/notifications/telegram/check/', state({ telegram_connected: true }))
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(ChannelsPanel, {}, pinia)
    await settle()
    await wrapper.findAll('button').find((b) => b.text() === 'Połącz z Telegramem')!.trigger('click')
    await settle()
    expect(open).toHaveBeenCalledWith('https://t.me/FlatFlowBot?start=abc', '_blank', 'noopener')
    await wrapper.findAll('button').find((b) => b.text() === 'Sprawdź połączenie')!.trigger('click')
    await settle()
    expect(wrapper.text()).toContain('Połączono')
    expect(wrapper.find('input[aria-label="Rachunki i wpłaty: Telegram"]').exists()).toBe(true)
  })

  it('saves the WhatsApp number (from the profile) and the key, then offers a test', async () => {
    answers.set('PUT /api/notifications/whatsapp/', state({ whatsapp_connected: true, whatsapp_hint: '200' }))
    answers.set('POST /api/notifications/whatsapp/test/', undefined)
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(ChannelsPanel, {}, pinia)
    await settle()
    expect((wrapper.find('input[type="tel"]').element as HTMLInputElement).value).toBe('+48600100200')
    await wrapper.find('input[type="password"]').setValue('abc123')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(requests.find((r) => r.method === 'PUT')!.body).toEqual({ phone: '+48600100200', apikey: 'abc123' })
    expect(wrapper.text()).toContain('Numer …200')
    expect(wrapper.find('input[type="password"]').exists()).toBe(false)
    await wrapper.findAll('button').find((b) => b.text() === 'Wyślij test')!.trigger('click')
    await settle()
    expect(requests.some((r) => r.path === '/api/notifications/whatsapp/test/')).toBe(true)
  })
})
