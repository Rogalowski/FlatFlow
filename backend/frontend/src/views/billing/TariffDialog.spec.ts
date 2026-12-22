import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, requests } from '@/test/setup'
import TariffDialog from '@/views/billing/TariffDialog.vue'

const GAS: Schemas['TariffOut'] = {
  id: 4,
  utility_service_id: 2,
  name: 'Gaz W-1.1',
  valid_from: '2026-01-01',
  valid_to: null,
  vat_rate: '0.2300',
  conversion_factor: '11.20000',
  split_method: 'BY_ROOM_WEIGHT',
  is_template: false,
  components: [
    { id: 1, name: 'Paliwo gazowe', component_type: 'VARIABLE_UNIT', unit_price_net: '0.208000', sort_order: 0 },
    { id: 2, name: 'Opłata abonamentowa', component_type: 'FIXED_MONTHLY_PRORATED', unit_price_net: '6.140000', sort_order: 1 },
    { id: 3, name: 'Dystrybucja stała', component_type: 'FIXED_MONTHLY_PRORATED', unit_price_net: '12.180000', sort_order: 2 },
  ],
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-05-10T12:00:00'))
  answers.set('POST /api/apartments/1/tariffs/', GAS)
})

afterEach(() => {
  vi.useRealTimers()
})

describe('a new tariff version from an existing one', () => {
  it('starts with every component and setting, from the 1st of next month', async () => {
    const pinia = freshPinia()
    signIn(pinia, true)
    const wrapper = await mountApp(TariffDialog, { props: { utilityId: 2, from: GAS, visible: false } }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()
    expect(wrapper.text()).toContain('Nowa wersja od…')
    expect((wrapper.find('input[type="date"]').element as HTMLInputElement).value).toBe('2026-06-01')

    // Only the fuel price changes
    const prices = wrapper.findAll('input').filter((i) => i.attributes('placeholder') === 'Cena netto')
    expect(prices).toHaveLength(3)
    await prices[0]!.setValue('0,231')
    await wrapper.find('form').trigger('submit')
    await settle()
    const body = requests.find((r) => r.method === 'POST')!.body as Record<string, unknown>
    expect(body).toMatchObject({
      utility_service_id: 2,
      name: 'Gaz W-1.1',
      valid_from: '2026-06-01',
      valid_to: null,
      vat_rate: '0.23',
      conversion_factor: '11.20000',
      split_method: 'BY_ROOM_WEIGHT',
      is_template: false,
    })
    expect((body.components as { name: string; unit_price_net: string }[]).map((c) => [c.name, c.unit_price_net])).toEqual([
      ['Paliwo gazowe', '0.231'],
      ['Opłata abonamentowa', '6.140000'],
      ['Dystrybucja stała', '12.180000'],
    ])
  })
})
