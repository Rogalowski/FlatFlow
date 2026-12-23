import { beforeEach, describe, expect, it } from 'vitest'

import ContactPanel from '@/components/ContactPanel.vue'
import { useSessionStore } from '@/stores/session'
import { CONFIG, ME } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'

beforeEach(() => {
  answers.clear()
  sessionStorage.clear()
  requests.length = 0
})

async function panel(demo_until: string | null = null, id = ME.id) {
  const pinia = freshPinia()
  const session = useSessionStore(pinia)
  session.config = CONFIG
  session.me = { ...ME, id, demo_until }
  return mountApp(ContactPanel, {}, pinia)
}

describe('writing to the people who run the service', () => {
  it('sends the message and clears the field, but keeps the text when it failed', async () => {
    const wrapper = await panel()
    const text = wrapper.get('textarea')
    const send = async (answer: unknown) => {
      answers.set('POST /api/contact/', answer)
      await wrapper.get('form').trigger('submit')
      await settle()
      return [text.element.value, wrapper.emitted('sent')?.length ?? 0]
    }
    expect((wrapper.get('button').element as HTMLButtonElement).disabled).toBe(true)
    await text.setValue(' Pomysł ')
    expect(await send(new Reply(503, { code: 'mail_failed', detail: '' }))).toEqual([' Pomysł ', 0])
    expect(await send(undefined)).toEqual(['', 1])
    expect(requests.map((r) => r.body)).toEqual([{ message: 'Pomysł' }, { message: 'Pomysł' }])
  })

  it('keeps the unsent text of this person until it is sent', async () => {
    const text = (wrapper: Awaited<ReturnType<typeof panel>>) => wrapper.get('textarea').element.value
    const first = await panel()
    await first.get('textarea').setValue('Wykres się nie')
    first.unmount()
    expect(text(await panel(null, 99))).toBe('')
    const second = await panel()
    expect(text(second)).toBe('Wykres się nie')
    answers.set('POST /api/contact/', undefined)
    await second.get('form').trigger('submit')
    await settle()
    second.unmount()
    expect(text(await panel())).toBe('')
  })

  it('has only the address in the demo, which sends nothing', async () => {
    const wrapper = await panel('2026-12-24T10:00:00Z')
    expect(wrapper.text()).toBe('Demo niczego nie wysyła. Napisz ze swojej poczty na kontakt@example.com')
    expect(wrapper.get('a').attributes('href')).toBe('mailto:kontakt@example.com')
  })
})
