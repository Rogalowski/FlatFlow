/**
 * Usage statistics (H10 of stage 10): the screens a logged-in person opens (route names) and the
 * controls clicked, named by the i18n key of their label or by the route of the link — only the
 * app's own words, never what was typed. Sent in batches every 15 s and when the tab is hidden;
 * the superuser reads the summary under /user-stats. Off in tests. The screens open without a login
 * also count as visits of the site (visits.ts).
 */
import type { Router } from 'vue-router'

import { api } from '@/api/client'
import { i18n } from '@/i18n'
import { countVisit } from '@/lib/visits'
import { useSessionStore } from '@/stores/session'

type Kind = 'VIEW' | 'CLICK'
interface UsageEvent {
  kind: Kind
  name: string
  route: string
}

const FLUSH_MS = 15_000
const BATCH = 50
const NAME = /^[A-Za-z0-9_.:-]{1,120}$/
const CLICKABLE = 'button, a, [role="menuitem"], summary'

let queue: UsageEvent[] = []
let labels = new Map<string, string>()
let labelsOf = ''

/** Label text → its i18n key in the current language (first key wins). */
function flatten(messages: unknown, prefix: string, into: Map<string, string>): void {
  if (!messages || typeof messages !== 'object') return
  for (const [key, value] of Object.entries(messages as Record<string, unknown>)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (typeof value === 'string') {
      const text = value.replace(/\s+/g, ' ').trim()
      if (text && !into.has(text)) into.set(text, path)
    } else {
      flatten(value, path, into)
    }
  }
}

export function keyOfLabel(text: string): string | undefined {
  const locale = String(i18n.global.locale.value)
  if (labelsOf !== locale) {
    labels = new Map()
    flatten(i18n.global.getLocaleMessage(locale), '', labels)
    labelsOf = locale
  }
  return labels.get(text.replace(/\s+/g, ' ').trim())
}

/** What a click is called in the statistics, or nothing (free text, numbers, names). */
export function nameOfClick(target: Element, router: Router): string | undefined {
  const control = target.closest(CLICKABLE)
  if (!control) return undefined
  if (control instanceof HTMLAnchorElement && control.href) {
    const url = new URL(control.href, window.location.origin)
    if (url.origin === window.location.origin && !url.pathname.startsWith('/api/')) {
      const route = router.resolve(url.pathname)
      if (route.name && route.name !== 'not-found') return `link:${String(route.name)}`
    }
  }
  const text = control.getAttribute('aria-label') ?? control.textContent ?? ''
  // The account button is labelled with the name of the person: its title says what it is
  return (text.length <= 200 ? keyOfLabel(text) : undefined) ?? keyOfLabel(control.getAttribute('title') ?? '')
}

function push(kind: Kind, name: string, route: string): void {
  const session = useSessionStore()
  if (!session.me || session.isDemo || !NAME.test(name)) return
  queue.push({ kind, name, route: NAME.test(route) ? route : '' })
  if (queue.length >= BATCH) void flush()
}

async function flush(keepalive = false): Promise<void> {
  if (!queue.length || !useSessionStore().me) return
  const events = queue.splice(0, BATCH)
  try {
    await api.POST('/api/usage/events/', { body: { events }, keepalive })
  } catch {
    // Statistics never get in the way: a lost batch is just lost
  }
}

export function installUsage(router: Router): void {
  if (import.meta.env.MODE === 'test') return
  const current = () => String(router.currentRoute.value.name ?? '')
  router.afterEach((to, from, failure) => {
    if (failure) return
    if (to.name) push('VIEW', String(to.name), String(to.name))
    // The steps of logging in (a link from a mail, the way back from Google) are not visits
    if (to.meta.public && !to.path.startsWith('/auth/') && to.path !== from.path) countVisit(to.path)
  })
  document.addEventListener(
    'click',
    (event) => {
      const name = event.target instanceof Element ? nameOfClick(event.target, router) : undefined
      if (name) push('CLICK', name, current())
    },
    { capture: true },
  )
  window.setInterval(() => void flush(), FLUSH_MS)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') void flush(true)
  })
}

/** Tests: what is waiting to be sent. */
export function pending(): readonly UsageEvent[] {
  return queue
}

export function resetUsage(): void {
  queue = []
}
