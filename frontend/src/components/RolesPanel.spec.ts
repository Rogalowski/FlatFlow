import { beforeEach, expect, it } from 'vitest'

import RolesPanel from '@/components/RolesPanel.vue'
import { useSessionStore } from '@/stores/session'
import { ME, membership } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply } from '@/test/setup'

const APARTMENTS = [
  membership({ id: 1, name: 'Kawalerka', is_owner: true }),
  membership({ id: 2, name: 'Dawny pokój' }),
  membership({ id: 3, name: 'Dom', kind: 'FAMILY', is_owner: true }),
  membership({ id: 4, name: 'Mieszkanie', kind: 'SHARED', manages: ['EXPENSES', 'WASTE'], modules: ['EXPENSES', 'CLEANING'] }),
]
const ROLES = ['OWNER_RESIDENT', 'FORMER', 'OWNER_RESIDENT', 'TENANT']

beforeEach(() => answers.clear())

async function rows(answer: unknown) {
  answers.set('GET /api/apartments/overview/', answer)
  const pinia = freshPinia()
  useSessionStore(pinia).me = { ...ME, apartments: APARTMENTS }
  const wrapper = await mountApp(RolesPanel, {}, pinia)
  await settle()
  return wrapper.findAll('li').map((li) => li.findAll('span').map((s) => s.text()))
}

it('says who I am in each apartment, and what a co-manager edits there', async () => {
  expect(await rows(APARTMENTS.map(({ id, kind }, i) => ({ id, kind, role: ROLES[i] })))).toEqual([
    ['Kawalerka', 'Właściciel, mieszka tu'],
    ['Dawny pokój', 'Były mieszkaniec'],
    ['Dom', 'Prowadzący'],
    ['Mieszkanie', 'Współprowadzący', 'Prowadzi: Zakupy'],
  ])
})

it('falls back to what the session knows when the overview fails', async () => {
  const roles = (await rows(new Reply(500, { code: 'server_error', detail: 'x' }))).map((r) => r[1])
  expect(roles).toEqual(['Właściciel', 'Mieszkaniec', 'Prowadzący', 'Współprowadzący'])
})
