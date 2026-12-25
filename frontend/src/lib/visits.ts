/**
 * Visits to the pages open without a login, counted in Umami Cloud (G13 of stage 16). Our own
 * request to their documented API, not their script: a foreign script could do anything as whoever
 * is logged in. Umami gets the path without the query, where a login link has its token. Without
 * the id of the site in the page (development, tests) nothing is sent; nor for a browser that asks
 * not to be tracked.
 */
const GATEWAY = 'https://gateway.umami.is/api/send' // its host is in SECURE_CSP (settings.py) too

let inside = false // the page before was ours

/** The site the visitor came from, without the address of the page; `/` = our own. */
function cameFrom(): string {
  if (inside) return '/'
  if (!document.referrer) return ''
  const { protocol, host } = new URL(document.referrer)
  return host === window.location.host ? '/' : `${protocol}//${host}`
}

export function countVisit(path: string): void {
  const website = document.querySelector<HTMLMetaElement>('meta[name="umami-website"]')?.content
  const { doNotTrack, globalPrivacyControl } = navigator as Navigator & { globalPrivacyControl?: boolean }
  if (!website || doNotTrack === '1' || globalPrivacyControl) return
  const payload = {
    website,
    url: path,
    title: document.title,
    referrer: cameFrom(),
    hostname: window.location.hostname,
    language: navigator.language,
    screen: `${window.screen.width}x${window.screen.height}`,
  }
  inside = true
  fetch(GATEWAY, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ type: 'event', payload }),
    credentials: 'omit',
    referrerPolicy: 'no-referrer',
    keepalive: true, // also when the visitor leaves at once
    priority: 'low',
  }).catch(() => {}) // an ad blocker, or Umami out of order: nobody has to know
}
