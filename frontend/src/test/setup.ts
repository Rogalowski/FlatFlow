/**
 * Vitest setup: `fetch` answers from `answers` (the API client keeps the fetch it was created with,
 * so the stub must exist before any module imports it), and jsdom gets the dialog methods.
 */
import { vi } from 'vitest'

/** An answer with another status than 200 / 204. */
export class Reply {
  constructor(
    readonly status: number,
    readonly body?: unknown,
  ) {}
}

type Answer = unknown | Reply | ((body: unknown) => unknown)

/** `"GET /api/auth/me/"` → JSON body, a `Reply`, a promise of one (a slow answer), or a function of the request
 *  body. */
export const answers = new Map<string, Answer>()
export const requests: { method: string; path: string; body: unknown; csrf: string | null }[] = []

vi.stubGlobal('fetch', async (input: Request | string, init?: RequestInit) => {
  const request = input instanceof Request ? input : new Request(new URL(input, 'http://localhost'), init)
  const url = new URL(request.url)
  const text = request.method === 'GET' ? '' : await request.text()
  const body = text ? JSON.parse(text) : null
  const key = `${request.method} ${url.pathname}`
  requests.push({ method: request.method, path: url.pathname + url.search, body, csrf: request.headers.get('X-CSRFToken') })
  if (!answers.has(key)) return Response.json({ code: 'not_found', detail: key }, { status: 404 })
  const answer = answers.get(key)
  const data = await (typeof answer === 'function' ? (answer as (b: unknown) => unknown)(body) : answer)
  if (data instanceof Reply) {
    return data.body === undefined ? new Response(null, { status: data.status }) : Response.json(data.body, { status: data.status })
  }
  return data === undefined ? new Response(null, { status: 204 }) : Response.json(data)
})

// jsdom has <dialog> but not its modal methods: open / close by the attribute
HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
  this.open = true
}
HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
  this.open = false
}