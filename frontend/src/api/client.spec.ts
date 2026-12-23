import { beforeEach, describe, expect, it, vi } from 'vitest'

import { answers, Reply, requests } from '@/test/setup'

import { ApiFailure, api, call, handleSignedOut } from './client'

const CONFIG = { app_name: 'Mieszkownik', allow_public_signup: false, allow_demo: false, languages: ['pl', 'en'], donate_url: '' }

beforeEach(() => {
  answers.clear()
  requests.length = 0
  document.cookie = 'csrftoken=abc123'
})

describe('the API client', () => {
  it('sends the CSRF token with changing requests only', async () => {
    answers.set('GET /api/config/', CONFIG)
    answers.set('POST /api/auth/logout/', undefined)
    expect(await call(api.GET('/api/config/'))).toEqual(CONFIG)
    await call(api.POST('/api/auth/logout/'))
    expect(requests.map((r) => [r.method, r.csrf])).toEqual([
      ['GET', null],
      ['POST', 'abc123'],
    ])
  })

  it('turns an error answer into an ApiFailure with its code', async () => {
    answers.set('POST /api/auth/request-link/', new Reply(429, { code: 'rate_limited', detail: 'Too many' }))
    const failure = call(api.POST('/api/auth/request-link/', { body: { email: 'a@b.pl' } }))
    await expect(failure).rejects.toBeInstanceOf(ApiFailure)
    await expect(failure).rejects.toMatchObject({ status: 429, code: 'rate_limited', message: 'Too many' })
  })

  it('reports a lost session or revoked access, but not for the /me check itself', async () => {
    const signedOut = vi.fn()
    handleSignedOut(signedOut)
    answers.set('GET /api/auth/me/', new Reply(401, { code: 'not_authenticated', detail: '' }))
    await expect(call(api.GET('/api/auth/me/'))).rejects.toMatchObject({ status: 401 })
    expect(signedOut).not.toHaveBeenCalled()

    answers.set('GET /api/notifications/', new Reply(401, { code: 'not_authenticated', detail: '' }))
    await expect(call(api.GET('/api/notifications/'))).rejects.toMatchObject({ status: 401 })
    answers.set('GET /api/cleaning-swaps/', new Reply(403, { code: 'access_revoked', detail: '' }))
    await expect(call(api.GET('/api/cleaning-swaps/'))).rejects.toMatchObject({ code: 'access_revoked' })
    expect(signedOut.mock.calls.map(([problem]) => problem.code)).toEqual(['not_authenticated', 'access_revoked'])

    // A blocked former tenant opening a link: MagicView shows the reason, nothing redirects
    answers.set('POST /api/auth/verify-token/', new Reply(403, { code: 'access_revoked', detail: '' }))
    await expect(call(api.POST('/api/auth/verify-token/', { body: { token: 'x' } }))).rejects.toMatchObject({ code: 'access_revoked' })
    expect(signedOut).toHaveBeenCalledTimes(2)
  })
})
