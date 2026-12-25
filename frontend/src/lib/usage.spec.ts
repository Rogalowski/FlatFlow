import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

import { i18n } from '@/i18n'
import { keyOfLabel, nameOfClick } from '@/lib/usage'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers } from '@/test/setup'

const blank = { template: '<div />' }
const router = createRouter({
  history: createMemoryHistory(),
  routes: [
    { path: '/apartments/:apartmentId/expenses', name: 'expenses', component: blank },
    { path: '/:any(.*)*', name: 'not-found', component: blank },
  ],
})

function element(html: string): Element {
  const box = document.createElement('div')
  box.innerHTML = html
  return box.firstElementChild!.firstElementChild ?? box.firstElementChild!
}

describe('usage statistics (H10 of stage 10)', () => {
  it('names a click by the i18n key of its label or the route of its link, never by free text', () => {
    i18n.global.locale.value = 'pl'
    expect(keyOfLabel('  Wyloguj ')).toBe('nav.logout')
    expect(nameOfClick(element('<button type="button"><span>Wyloguj</span></button>'), router)).toBe('nav.logout')
    expect(nameOfClick(element('<a href="/apartments/1/expenses"><span>x</span></a>'), router)).toBe('link:expenses')
    expect(nameOfClick(element('<button type="button">Kamil Lis 459,89 zł</button>'), router)).toBeUndefined()
    expect(nameOfClick(element('<button aria-label="Moje konto: Kamil" title="Moje konto">Kamil</button>'), router)).toBe('account.title')
    i18n.global.locale.value = 'en'
    expect(nameOfClick(element('<button aria-label="Log out">↪</button>'), router)).toBe('nav.logout')
    i18n.global.locale.value = 'pl'
  })

  it('shows the superuser the labels people saw', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    answers.set('GET /api/usage/stats/', {
      days: 30,
      users_total: 3,
      active_1: 1,
      active_7: 2,
      active_30: 3,
      views: 10,
      clicks: 4,
      per_day: [],
      pages: [{ name: 'notifications', count: 6 }],
      actions: [{ name: 'nav.logout', count: 3 }, { name: 'link:usage', count: 1 }],
      people: [{ id: 1, display_name: 'Ola', email: 'ola@example.com', events: 14, views: 10, clicks: 4, last_seen: new Date().toISOString(), top_page: 'notifications' }],
    })
    const { default: UsageView } = await import('@/views/UsageView.vue')
    const wrapper = await mountApp(UsageView, {}, pinia)
    await settle()
    const text = wrapper.text()
    expect(text).toContain('Aktywni (24 h)')
    expect(text).toContain('Wyloguj')
    expect(text).toContain('Link: Statystyki')
    expect(text).toContain('ola@example.com')
  })
})
