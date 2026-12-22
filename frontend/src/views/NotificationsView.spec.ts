import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'
import NotificationsView from '@/views/NotificationsView.vue'

const notice = (id: number): Schemas['NotificationOut'] => ({
  id,
  apartment_id: 1,
  event_type: 'EXPENSE_ADDED',
  title: `Zakup ${id}`,
  body: '',
  action_url: '/apartments/1/expenses',
  related_object_type: '',
  related_object_id: null,
  is_read: false,
  read_at: null,
  email_sent: false,
  created_at: '2026-12-20T10:00:00Z',
})

let scrolledIn: IntersectionObserverCallback | null = null

class FakeObserver {
  constructor(callback: IntersectionObserverCallback) {
    scrolledIn = callback
  }
  observe() {}
  unobserve() {}
  disconnect() {}
}

function scrollToEnd() {
  scrolledIn!([{ isIntersecting: true } as IntersectionObserverEntry], {} as IntersectionObserver)
}

const listed = () => requests.filter((r) => r.path.startsWith('/api/notifications/?'))

beforeEach(() => {
  answers.clear()
  requests.length = 0
  vi.stubGlobal('IntersectionObserver', FakeObserver)
  answers.set('GET /api/cleaning-swaps/', [])
  answers.set('GET /api/ownership-transfers/', [])
  // Page 1: ids 40..21, page 2 (cursor "p2"): 20..11 and the end
  answers.set('GET /api/notifications/', () => {
    const second = requests.at(-1)!.path.includes('cursor=p2')
    const ids = second ? [20, 19, 18, 17, 16, 15, 14, 13, 12, 11] : Array.from({ length: 20 }, (_, i) => 40 - i)
    return {
      results: ids.map(notice),
      next: second ? null : 'http://localhost/api/notifications/?cursor=p2&page_size=20',
      previous: null,
    }
  })
})

describe('the full list of notifications', () => {
  it('loads the next page when the end scrolls into view, until there is none', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(NotificationsView, {}, pinia)
    await settle()
    expect(listed().map((r) => r.path)).toEqual(['/api/notifications/?page_size=20&unread_only=false'])
    expect(wrapper.findAll('li')).toHaveLength(20)
    expect(wrapper.text()).toContain('Pokaż więcej')

    scrollToEnd()
    await settle()
    expect(listed().at(-1)!.path).toContain('cursor=p2')
    expect(wrapper.findAll('li')).toHaveLength(30)
    expect(wrapper.text()).not.toContain('Pokaż więcej')

    scrollToEnd()
    await settle()
    expect(listed()).toHaveLength(2)
  })

  it('starts again with only the unread ones', async () => {
    const pinia = freshPinia()
    signIn(pinia)
    const wrapper = await mountApp(NotificationsView, {}, pinia)
    await settle()
    await wrapper.find('input[type="checkbox"]').setValue(true)
    await settle()
    expect(listed().at(-1)!.path).toBe('/api/notifications/?page_size=20&unread_only=true')
    expect(wrapper.findAll('li')).toHaveLength(20)
  })
})
