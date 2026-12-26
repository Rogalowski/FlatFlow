/**
 * The typed API client (openapi-fetch on the schema from `manage.py export_openapi`).
 *
 * Same origin as the page: the session cookie goes along, and changing requests carry the CSRF
 * token from the `csrftoken` cookie. `call()` turns an error answer `{code, detail}` into an
 * `ApiFailure` whose `code` the views translate (`errors.<code>`).
 */
import createClient, { type Middleware } from 'openapi-fetch'

import type { components, paths } from './schema'

export type Schemas = components['schemas']

const SAFE_METHODS = new Set(['GET', 'HEAD', 'OPTIONS'])

export class ApiFailure extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, detail: string) {
    super(detail)
    this.status = status
    this.code = code
  }
}

function cookie(name: string): string | undefined {
  return document.cookie
    .split('; ')
    .find((part) => part.startsWith(`${name}=`))
    ?.slice(name.length + 1)
}

let onSignedOut: (problem: ApiFailure) => void = () => {}

/** What to do when the session is gone (401) or the access was revoked (403 access_revoked). */
export function handleSignedOut(handler: (problem: ApiFailure) => void): void {
  onSignedOut = handler
}

const csrf: Middleware = {
  onRequest({ request }) {
    if (!SAFE_METHODS.has(request.method)) {
      const token = cookie('csrftoken')
      if (token) request.headers.set('X-CSRFToken', token)
    }
    return request
  },
}

/** 401 anywhere but the auth endpoints, or 403 `access_revoked`: the session is over here. The
 * auth endpoints (`/me` check, `verify-token`) handle these answers in their views. */
const sessionWatch: Middleware = {
  async onResponse({ request, response }) {
    if (new URL(request.url).pathname.startsWith('/api/auth/')) return undefined
    if (response.status === 401) {
      onSignedOut(new ApiFailure(401, 'not_authenticated', ''))
    } else if (response.status === 403) {
      const body: unknown = await response.clone().json().catch(() => null)
      if (body && typeof body === 'object' && 'code' in body && body.code === 'access_revoked') {
        onSignedOut(new ApiFailure(403, 'access_revoked', ''))
      }
    }
    return undefined
  },
}

export const api = createClient<paths>({ baseUrl: window.location.origin, credentials: 'same-origin' })
api.use(csrf, sessionWatch)

interface Answer<T> {
  data?: T
  error?: unknown
  response: Response
}

function failure(status: number, error: unknown): ApiFailure {
  if (error && typeof error === 'object' && 'code' in error) {
    const { code, detail } = error as { code: unknown; detail?: unknown }
    return new ApiFailure(status, String(code), typeof detail === 'string' ? detail : '')
  }
  return new ApiFailure(status, 'error', '')
}

/** No answer at all: nothing is known about the change, and a reload would fail as well. */
export function isOffline(error: unknown): boolean {
  return error instanceof ApiFailure && error.code === 'network'
}

/** The data of a successful answer, else an `ApiFailure` (`network` when there is no answer). */
export async function call<T>(request: Promise<Answer<T>>): Promise<T> {
  let answer: Answer<T>
  try {
    answer = await request
  } catch {
    throw new ApiFailure(0, 'network', '')
  }
  const { data, error, response } = answer
  if (response.ok) return data as T
  throw failure(response.status, error)
}

/** The `cursor` of a page's `next` URL (cursor pages: notifications, the change log). */
export function nextCursor(next: string | null | undefined): string | null {
  return next ? new URL(next, window.location.origin).searchParams.get('cursor') : null
}
