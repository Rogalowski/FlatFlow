import { afterEach, describe, expect, it, vi } from 'vitest'

import { keepTheme } from '@/lib/stored-theme'

/** The button of `backend/config/templates/public/base.html`. */
async function openPage(): Promise<HTMLElement> {
  document.body.innerHTML = '<button type="button" id="theme-switch" aria-pressed="false"></button>'
  vi.resetModules()
  await import('@/public')
  return document.querySelector<HTMLElement>('#theme-switch')!
}

afterEach(() => {
  keepTheme(false)
  localStorage.clear()
  document.body.innerHTML = ''
})

describe('the theme switch of the public pages', () => {
  it('turns the dark theme on and off, and the app starts with the choice', async () => {
    const button = await openPage()
    expect(button.getAttribute('aria-pressed')).toBe('false')
    button.click()
    expect([document.documentElement.dataset.theme, localStorage.getItem('mieszkownik.theme')]).toEqual(['dark', 'dark'])
    expect(button.getAttribute('aria-pressed')).toBe('true')
    expect((await import('@/lib/theme')).isDark.value).toBe(true)
    button.click()
    expect([document.documentElement.dataset.theme, localStorage.getItem('mieszkownik.theme')]).toEqual([undefined, 'light'])
  })

  it('shows the theme chosen before', async () => {
    keepTheme(true)
    expect((await openPage()).getAttribute('aria-pressed')).toBe('true')
  })
})
