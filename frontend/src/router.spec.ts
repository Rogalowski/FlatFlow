import { describe, expect, it } from 'vitest'

import { i18n } from '@/i18n'
import { router, setTitle } from '@/router'
import { freshPinia } from '@/test/mount'

describe('the screens open without a login', () => {
  it('have nothing about a person or an apartment in the path: Umami gets it (G13 of stage 16)', () => {
    const open = router.getRoutes().filter((route) => route.meta.public)
    expect(open.length).toBeGreaterThan(0)
    expect(open.filter((route) => route.path.includes(':'))).toEqual([])
  })
})

describe('the tab title', () => {
  it('names the view in the current language, then the app', () => {
    freshPinia()
    const route = router.resolve('/apartments/3/billing/charts')
    i18n.global.locale.value = 'pl'
    setTitle(route)
    expect(document.title).toBe('Wykresy zużycia · Mieszkownik')
    i18n.global.locale.value = 'en'
    setTitle(route)
    expect(document.title).toBe('Usage charts · Mieszkownik')
    i18n.global.locale.value = 'pl'
  })
})
