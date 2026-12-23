import { describe, expect, it } from 'vitest'

import { i18n } from '@/i18n'
import { router, setTitle } from '@/router'
import { freshPinia } from '@/test/mount'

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
