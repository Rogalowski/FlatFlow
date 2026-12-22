import { afterEach, describe, expect, it, vi } from 'vitest'

import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp } from '@/test/mount'
import ReportsView from '@/views/ReportsView.vue'

async function mountAt(path: string) {
  const pinia = freshPinia()
  signIn(pinia)
  return mountApp(ReportsView, {}, pinia, path)
}

function button(wrapper: Awaited<ReturnType<typeof mountAt>>, text: string) {
  return wrapper.findAll('button').find((b) => b.text() === text)!
}

afterEach(() => {
  vi.useRealTimers()
})

describe('the reports page', () => {
  it('offers last month by default, in January the December of the year before', async () => {
    vi.useFakeTimers({ now: new Date(2027, 0, 10, 12), toFake: ['Date'] })
    const wrapper = await mountAt('/apartments/1/reports')
    expect(wrapper.find('a').attributes('href')).toBe('/api/apartments/1/reports/pdf/?year=2026&scope=all&lang=pl&month=12')
  })

  it('takes the month from the address and builds a year report of one part in English', async () => {
    const wrapper = await mountAt('/apartments/1/reports?year=2026&month=8')
    expect(wrapper.find('a').attributes('href')).toContain('year=2026&scope=all&lang=pl&month=8')
    await button(wrapper, 'Rok').trigger('click')
    await button(wrapper, 'Zakupy').trigger('click')
    await button(wrapper, 'English').trigger('click')
    expect(wrapper.find('a').attributes('href')).toBe('/api/apartments/1/reports/pdf/?year=2026&scope=expenses&lang=en')
  })
})
