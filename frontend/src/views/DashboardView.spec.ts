import { beforeEach, describe, expect, it } from 'vitest'

import type { Schemas } from '@/api/client'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useSessionStore, type Membership } from '@/stores/session'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import DashboardView from '@/views/DashboardView.vue'

const person = (id: number, name: string) => ({ id, display_name: name, color_hex: '#2D6A4F' })
const duty = (id: number, name: string, who: { id: number; display_name: string; color_hex: string }, status = 'PENDING') => ({
  id,
  schedule_slot_id: 1,
  week_start: '2026-12-21',
  duty_type_id: id,
  duty_name: name,
  color_hex: '#2D6A4F',
  assigned_date: null,
  users: [who],
  status,
  completed_by_id: null,
  completed_at: null,
  note: '',
  booked_by_id: null,
})

function board(owner: boolean): Schemas['DashboardOut'] {
  const kitchen = duty(2, 'Kuchnia', person(7, 'Ola'))
  return {
    today: '2026-12-22',
    utilities: {
      latest: { year: 2026, month: 11, cost: '459.89' },
      change_percent: '12.4',
      series: [6, 7, 8, 9, 10, 11].map((month) => ({ year: 2026, month, cost: month === 9 ? null : '400.00' })),
      draft: owner ? { id: 12, label: '12/2026' } : null,
    },
    payments: {
      own_due: owner ? null : '152.30',
      own_overdue_count: owner ? null : 1,
      own_next: owner ? null : { billing_period_id: 10, label: '10/2026', due_date: '2026-11-09', remaining_amount: '52.30', payment_status: 'PARTIAL' },
      to_collect: owner ? '1234.56' : null,
      paid_count: owner ? 2 : null,
      share_count: owner ? 3 : null,
      open_count: owner ? 3 : null,
      open: owner
        ? [
            { share_id: 40, label: '10/2026', display_name: 'Bartek', color_hex: '#FACC15', due_date: '2026-11-09', remaining_amount: '320.00' },
            { share_id: 41, label: '11/2026', display_name: 'Celina', color_hex: '#2563EB', due_date: '2026-12-28', remaining_amount: '149.02' },
          ]
        : null,
    },
    expenses: {
      billing_year: 2026,
      year_spent: '1234.56',
      month_spent: '120.00',
      next_user: { user_id: 7, display_name: 'Ola', color_hex: '#2D6A4F', total: '-5.00' },
    },
    cleaning: {
      has_duties: true,
      week: { week_start: '2026-12-21', week_end: '2026-12-27', planned: true, is_skipped: false, assignments: [duty(1, 'Łazienka', person(3, 'Jan'), 'DONE'), kitchen] },
      unplanned_weeks: 2,
      current_done: 1,
      current_total: 2,
      my_next: owner ? null : kitchen,
    },
    maintenance: [
      {
        id: 1,
        name: 'Okap',
        last_done_date: '2026-10-01',
        interval_days: 60,
        vendor_info: '',
        purchase_url: '',
        notify_email_enabled: true,
        last_notified_at: null,
        next_due_date: '2026-11-30',
        days_left: -22,
        state: 'OVERDUE',
      },
    ],
    waste: {
      days: [
        { date: '2026-12-23', pickups: [{ id: 1, fraction: 'PAPER', label: '', date: '2026-12-23' }, { id: 2, fraction: 'OTHER', label: 'Choinki', date: '2026-12-23' }] },
        { date: '2026-12-30', pickups: [{ id: 3, fraction: 'BIO', label: '', date: '2026-12-30' }] },
      ],
      last_date: '2026-12-30',
      ends_soon: true,
    },
    activity: [
      {
        id: 1,
        module: 'EXPENSES',
        action: 'CREATED',
        object_type: 'expenses.sharedexpense',
        object_id: 4,
        object_label: 'Papier',
        changes: {},
        people: {},
        actor_id: 3,
        actor_name: 'Jan',
        actor_color: '#1B4332',
        created_at: new Date(Date.now() - 2 * 3600 * 1000).toISOString(),
      },
    ],
  }
}

async function mountBoard(owner: boolean, answer: unknown = board(owner)) {
  answers.set('GET /api/apartments/1/dashboard/', answer)
  const pinia = freshPinia()
  signIn(pinia, owner)
  const wrapper = await mountApp(DashboardView, {}, pinia, '/apartments/1/dashboard')
  await settle()
  return wrapper
}

const text = (wrapper: Awaited<ReturnType<typeof mountBoard>>) => wrapper.text().replace(/\u00a0/g, ' ')

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

describe('the dashboard', () => {
  it('has only the tiles of the kind and the modules, and no payments in a family', async () => {
    const titles = async (fields: Partial<Membership>) => {
      answers.set('GET /api/apartments/1/dashboard/', board(true))
      const pinia = freshPinia()
      signIn(pinia, true, fields)
      const wrapper = await mountApp(DashboardView, {}, pinia, '/apartments/1/dashboard')
      await settle()
      return { titles: wrapper.findAll('section h2').map((h) => h.text()), shown: text(wrapper) }
    }
    const family = await titles({ kind: 'FAMILY' })
    expect(family.titles).toEqual(['Media, listopad 2026', 'Zakupy', 'Sprzątanie', 'Śmieci', 'Serwis', 'Ostatnie zmiany'])
    expect(family.shown).toContain('120,00 zł w tym miesiącu')
    expect(family.shown).not.toContain('Kupuje')
    expect(family.shown).not.toContain('Najniższa suma')
    expect(family.shown).toContain('Szkic 12/2026 czeka na publikację')
    expect((await titles({ modules: ['EXPENSES'] })).titles).toEqual(['Zakupy', 'Ostatnie zmiany'])
  })

  it('tells what waste goes out, and who runs the home when the dates end', async () => {
    const shown = text(await mountBoard(true)).replace(/\s+/g, ' ')
    expect(shown).toContain('JutroPapierChoinkiśroda, 30 grudniaBio')
    expect(shown).toContain('Dodaj terminy na kolejny okres')
    expect(text(await mountBoard(false))).not.toContain('Dodaj terminy')
    const empty = { ...board(true), waste: { days: [], last_date: null, ends_soon: true } }
    expect(text(await mountBoard(true, empty)).replace(/\s+/g, ' ')).toContain('Brak terminów wywozuDodaj terminy')
  })

  it('shows a resident his own bill, his turn and the month in one request', async () => {
    const wrapper = await mountBoard(false)
    expect(requests.map((r) => r.path)).toEqual(['/api/apartments/1/dashboard/'])
    const shown = text(wrapper)
    expect(shown).toContain('Do zapłaty')
    expect(shown).toContain('152,30 zł')
    expect(shown).toContain('najstarsze: 10/2026, termin minął 09.11.2026')
    expect(shown).toMatch(/Twoja kolej: Kuchnia\s*ten tydzień\s*Ten tydzień: zrobione 1 z 2\s*Czekają: Kuchnia \(Ola\)/)
    expect(shown).toContain('listopad 2026')
    expect(shown).toContain('O 12,4 % więcej niż miesiąc wcześniej')
    expect(shown).toContain('Kupuje Ola')
    expect(shown).toContain('Najniższa suma w tym roku: -5,00 zł')
    expect(shown).toContain('22 dni po terminie')
    expect(shown).toContain('2 godz. temu')
    expect(shown).not.toContain('Do odebrania')
    expect(shown).not.toContain('Dodaj wpłatę')
    expect(shown).not.toContain('Bez planu')
    const chart = wrapper.find('[role="img"]')
    expect(chart.attributes('aria-label')).toContain('wrzesień: brak rozliczenia')
    expect(wrapper.find('a[href="/apartments/1/billing/10"]').exists()).toBe(true)
  })

  it('shows the owner what to collect, the draft and a way to plan the weeks', async () => {
    const shown = text(await mountBoard(true))
    expect(shown).toContain('Do odebrania')
    expect(shown).toContain('1234,56 zł') // Polish groups thousands from 5 digits on
    expect(shown).toContain('Ostatnie rozliczenie: opłacone 2 z 3')
    expect(shown).toMatch(/Bartek\s*10\/2026, termin minął 09\.11\.2026\s*320,00 zł/)
    expect(shown).toMatch(/Celina\s*11\/2026, termin 28\.12\.2026\s*149,02 zł/)
    expect(shown).toContain('Zobacz pozostałe (1)')
    expect(shown).toContain('Szkic 12/2026 czeka na publikację')
    expect(shown).toContain('Bez planu: 2 z najbliższych 4 tygodni')
    expect(shown).toMatch(/Ten tydzień: zrobione 1 z 2\s*Czekają/)
  })

  it('records a payment of a person on the list and reads the amounts again', async () => {
    const wrapper = await mountBoard(true)
    answers.set('POST /api/shares/40/payments/', {})
    await wrapper.findAll('button').find((b) => b.text() === 'Dodaj wpłatę')!.trigger('click')
    await settle()
    const dialog = wrapper.find('dialog')
    expect(dialog.text()).toContain('Wpłata: Bartek, 10/2026')
    await dialog.find('form').trigger('submit')
    await settle()
    expect(requests.map((r) => `${r.method} ${r.path}`)).toEqual(['GET /api/apartments/1/dashboard/', 'POST /api/shares/40/payments/', 'GET /api/apartments/1/dashboard/'])
    expect(requests[1]!.body).toMatchObject({ amount: '320.00', payment_method: 'TRANSFER' })
    expect(wrapper.find('dialog form').exists()).toBe(false)
  })

  it('reads the amounts again when the payment is saved after its dialog was closed', async () => {
    const wrapper = await mountBoard(true)
    let answer = () => {}
    answers.set('POST /api/shares/40/payments/', new Promise((resolve) => (answer = () => resolve({}))))
    await wrapper.findAll('button').find((b) => b.text() === 'Dodaj wpłatę')!.trigger('click')
    await settle()
    await wrapper.find('dialog form').trigger('submit')
    await settle()
    wrapper.findComponent(UiDialog).vm.$emit('update:visible', false)
    await settle()
    expect(wrapper.find('dialog form').exists()).toBe(false)
    expect(requests.filter((r) => r.method === 'GET')).toHaveLength(1)
    answer()
    await settle()
    expect(requests.filter((r) => r.method === 'GET')).toHaveLength(2)
  })

  it('tells a co-manager of the bills that their own share is overdue', async () => {
    const data = board(true)
    data.payments = { ...board(false).payments, to_collect: '0.00', open_count: 0, open: [], paid_count: 2, share_count: 3 }
    answers.set('GET /api/apartments/1/dashboard/', data)
    const pinia = freshPinia()
    signIn(pinia, false, { kind: 'SHARED', manages: ['BILLING'] })
    const wrapper = await mountApp(DashboardView, {}, pinia, '/apartments/1/dashboard')
    await settle()
    expect(text(wrapper)).toMatch(/Twoje do zapłaty: 152,30 zł\s*Po terminie/)
    expect(text(wrapper)).not.toContain('Wszystko rozliczone.')
    expect(wrapper.find('a[href="/apartments/1/billing/10"]').exists()).toBe(true)
  })

  it('says when it did not load and tries again', async () => {
    const wrapper = await mountBoard(false, new Reply(500, { code: 'server_error', detail: 'x' }))
    expect(text(wrapper)).toContain('Nie udało się wczytać pulpitu.')
    answers.set('GET /api/apartments/1/dashboard/', board(false))
    await wrapper.findAll('button').find((b) => b.text() === 'Spróbuj ponownie')!.trigger('click')
    await settle()
    expect(text(wrapper)).toContain('Do zapłaty')
  })
})

describe('switching the apartment', () => {
  it('never shows the previous apartment amounts under the next one', async () => {
    const wrapper = await mountBoard(false)
    expect(text(wrapper)).toContain('152,30 zł')
    answers.set('GET /api/apartments/2/dashboard/', new Reply(500, { code: 'server_error', detail: 'x' }))
    useSessionStore().apartmentId = 2
    await settle()
    expect(text(wrapper)).toContain('Nie udało się wczytać pulpitu.')
    expect(text(wrapper)).not.toContain('152,30 zł')
  })
})
