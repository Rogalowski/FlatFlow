import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { useSessionStore } from '@/stores/session'
import { signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import DashboardView from '@/views/DashboardView.vue'

// jsdom has no canvas: the chart is a plain element here
vi.mock('vue-chartjs', async () => {
  const { defineComponent, h } = await import('vue')
  return {
    Bar: defineComponent({
      props: { data: { type: Object, required: true }, options: { type: Object, required: true } },
      setup: () => () => h('canvas'),
    }),
  }
})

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
    is_owner: owner,
    utilities: {
      latest: { year: 2026, month: 11, cost: '459.89' },
      previous: { year: 2026, month: 10, cost: '409.00' },
      change_percent: '12.4',
      series: [6, 7, 8, 9, 10, 11].map((month) => ({ year: 2026, month, cost: month === 9 ? null : '400.00' })),
      draft: owner ? { id: 12, label: '12/2026' } : null,
    },
    payments: {
      own_due: owner ? null : '152.30',
      own_overdue_count: owner ? null : 1,
      own_next: owner ? null : { billing_period_id: 10, label: '10/2026', due_date: '2026-11-09', remaining_amount: '52.30', payment_status: 'PARTIAL' },
      to_collect: owner ? '1234.56' : null,
      overdue_amount: owner ? '320.00' : null,
      overdue_count: owner ? 2 : null,
      paid_count: owner ? 2 : null,
      share_count: owner ? 3 : null,
    },
    expenses: {
      billing_year: 2026,
      year_spent: '1234.56',
      month_spent: '120.00',
      next_user: { user_id: 7, display_name: 'Ola', color_hex: '#2D6A4F', total: '-5.00' },
      ranking: [
        { user_id: 3, display_name: 'Jan', color_hex: '#1B4332', total: '450.00' },
        { user_id: 7, display_name: 'Ola', color_hex: '#2D6A4F', total: '-5.00' },
      ],
    },
    cleaning: {
      has_duties: true,
      weeks: [
        { week_start: '2026-12-21', week_end: '2026-12-27', planned: true, is_skipped: false, assignments: [duty(1, 'Łazienka', person(3, 'Jan'), 'DONE'), kitchen] },
        { week_start: '2026-12-28', week_end: '2027-01-03', planned: true, is_skipped: true, assignments: [] },
        { week_start: '2027-01-04', week_end: '2027-01-10', planned: false, is_skipped: false, assignments: [] },
        { week_start: '2027-01-11', week_end: '2027-01-17', planned: false, is_skipped: false, assignments: [] },
      ],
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
  it('shows a resident his own bill, his turn and the month in one request', async () => {
    const wrapper = await mountBoard(false)
    expect(requests.map((r) => r.path)).toEqual(['/api/apartments/1/dashboard/'])
    const shown = text(wrapper)
    expect(shown).toContain('Do zapłaty')
    expect(shown).toContain('152,30 zł')
    expect(shown).toContain('najstarsze: 10/2026 · termin 09.11.2026')
    expect(shown).toContain('Twoja kolej: Kuchnia · ten tydzień')
    expect(shown).toContain('Ten tydzień: zrobione 1 z 2')
    expect(shown).toContain('Tydzień pominięty')
    expect(shown).toContain('listopad 2026')
    expect(shown).toContain('+12,4 % względem poprzedniego miesiąca')
    expect(shown).toContain('Kupuje:')
    expect(shown).toContain('22 dni po terminie')
    expect(shown).toContain('2 godz. temu')
    expect(shown).not.toContain('Do odebrania')
    expect(shown).not.toContain('Zaplanuj')
    const chart = wrapper.find('[role="img"]')
    expect(chart.attributes('aria-label')).toContain('wrzesień: brak rozliczenia')
    expect(wrapper.find('a[href="/apartments/1/billing/10"]').exists()).toBe(true)
  })

  it('shows the owner what to collect, the draft and a way to plan the weeks', async () => {
    const shown = text(await mountBoard(true))
    expect(shown).toContain('Do odebrania')
    expect(shown).toContain('1234,56 zł') // Polish groups thousands from 5 digits on
    expect(shown).toContain('Ostatnie rozliczenie: opłacone 2 z 3')
    expect(shown).toContain('Po terminie: 320,00 zł (udziały: 2)')
    expect(shown).toContain('Szkic 12/2026 czeka na publikację')
    expect(shown).toContain('Zaplanuj (niezaplanowane tygodnie: 2)')
    expect(shown).toContain('Brak Twoich dyżurów.')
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
