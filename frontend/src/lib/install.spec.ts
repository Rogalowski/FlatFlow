import { beforeEach, describe, expect, it, vi } from 'vitest'

import InstallPanel from '@/components/InstallPanel.vue'
import { deviceOf, isInstalledApp, justInstalled, watchInstall } from '@/lib/install'
import { mountApp } from '@/test/mount'

const ANDROID = 'Mozilla/5.0 (Linux; Android 16; Pixel 10) AppleWebKit/537.36 Chrome/159.0.0.0 Mobile Safari/537.36'
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 Version/26.0 Mobile/15E148 Safari/604.1'
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/26.0 Safari/605.1.15'
const WINDOWS = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36'

const screen = Object.assign(new EventTarget(), { matches: false })
vi.stubGlobal('matchMedia', () => screen)
watchInstall()

beforeEach(() => {
  justInstalled.value = false
})

describe('installing the app', () => {
  it('tells the devices apart, an iPad from a Mac by its touch screen', () => {
    expect(deviceOf(ANDROID, 5)).toBe('android')
    expect(deviceOf(IPHONE, 5)).toBe('ios')
    expect(deviceOf(MAC, 5)).toBe('ios')
    expect(deviceOf(MAC, 0)).toBe('computer')
    expect(deviceOf(WINDOWS, 10)).toBe('computer')
  })

  it('has a button only when the browser can install, and opens its window once', async () => {
    const wrapper = await mountApp(InstallPanel)
    const button = () => wrapper.findAll('button').find((b) => b.text() === 'Zainstaluj')
    expect(button()).toBeUndefined()
    const prompt = vi.fn(() => Promise.resolve({ outcome: 'dismissed' as const }))
    const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt })
    window.dispatchEvent(event)
    await wrapper.vm.$nextTick()
    expect(event.defaultPrevented).toBe(true)
    await button()!.trigger('click')
    expect(prompt).toHaveBeenCalledTimes(1)
    expect(button()).toBeUndefined() // the browser takes no second try of the same event
    window.dispatchEvent(new Event('appinstalled'))
    await wrapper.vm.$nextTick()
    expect(wrapper.text()).toContain('Gotowe. Otwórz Mieszkownik z nowej ikony.')
    // Chrome on a computer moves the tab into the window of the app
    screen.matches = true
    screen.dispatchEvent(new Event('change'))
    expect(isInstalledApp.value).toBe(true)
  })

  it('has the steps for every device and says to log in with the code', async () => {
    const wrapper = await mountApp(InstallPanel)
    const pick = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)!.trigger('click')
    await pick('iPhone, iPad')
    expect(wrapper.findAll('li')).toHaveLength(3)
    expect(wrapper.text()).toContain('Do ekranu głównego')
    await pick('Android')
    expect(wrapper.text()).toContain('Dodaj do ekranu głównego')
    await pick('Komputer')
    expect(wrapper.text()).toContain('Dodaj do Docka')
    expect(wrapper.text()).toContain('kod z wiadomości')
  })
})
