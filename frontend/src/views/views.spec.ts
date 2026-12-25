import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { useNotificationsStore } from '@/stores/notifications'
import { useSessionStore } from '@/stores/session'
import { CONFIG, membership } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import SharePanel from '@/views/billing/SharePanel.vue'
import LoginView from '@/views/LoginView.vue'
import MagicView from '@/views/MagicView.vue'
import SignupView from '@/views/SignupView.vue'

const ME: Schemas['MeOut'] = {
  id: 7,
  email: 'ola@example.com',
  display_name: 'Ola',
  last_name: '',
  phone: '',
  preferred_language: 'pl',
  color_hex: '#2563EB',
  theme_from_color: false,
  is_staff: false,
  is_superuser: false,
  can_create_apartment: false,
  apartments: [membership()],
  unread_notifications: 0,
  demo_until: null,
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
  localStorage.clear()
})

describe('login', () => {
  it('asks for a link and says where it went, without telling whether the account exists', async () => {
    answers.set('POST /api/auth/request-link/', undefined)
    const wrapper = await mountApp(LoginView)
    await wrapper.find('input[type="email"]').setValue(' ola@example.com ')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(requests.at(-1)).toMatchObject({ method: 'POST', path: '/api/auth/request-link/', body: { email: 'ola@example.com' } })
    expect(wrapper.text()).toContain('Jeśli konto istnieje, wysłaliśmy na ola@example.com link i kod.')
    expect(wrapper.find('a[href*="/auth/magic"]').exists()).toBe(false)
  })

  it('shows the link itself under the message when the backend returns it (development)', async () => {
    const link = 'http://localhost:40088/auth/magic?token=abc'
    answers.set('POST /api/auth/request-link/', { link })
    const wrapper = await mountApp(LoginView)
    await wrapper.find('input[type="email"]').setValue('ola@example.com')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('Tryb deweloperski, link z maila:')
    expect(wrapper.find('a[href*="/auth/magic"]').attributes('href')).toBe(link)
  })

  it('says in development when no link was made, and goes back to the form', async () => {
    answers.set('POST /api/auth/request-link/', { link: null })
    const wrapper = await mountApp(LoginView)
    await wrapper.find('input[type="email"]').setValue('nikt@example.com')
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('link nie powstał')
    const back = wrapper.findAll('button').find((b) => b.text() === 'Wyślij ponownie albo zmień adres')
    await back!.trigger('click')
    expect(wrapper.get<HTMLInputElement>('input[type="email"]').element.value).toBe('nikt@example.com')
  })
})

describe('the code from the mail', () => {
  async function ask() {
    answers.set('POST /api/auth/request-link/', undefined)
    const wrapper = await mountApp(LoginView)
    await wrapper.find('input[type="email"]').setValue('ola@example.com')
    await wrapper.find('form').trigger('submit')
    await settle()
    const { challenge } = requests.at(-1)!.body as { challenge: string }
    return { wrapper, challenge }
  }
  const type = async (wrapper: Awaited<ReturnType<typeof ask>>['wrapper'], code: string) => {
    await wrapper.get('input[autocomplete="one-time-code"]').setValue(code)
    await wrapper.get('form').trigger('submit')
    await settle()
  }

  it('logs in the page that asked for the mail, also when typed with spaces', async () => {
    const { wrapper, challenge } = await ask()
    expect(challenge).toMatch(/^[0-9a-f-]{36}$/)
    answers.set('POST /api/auth/verify-code/', ME)
    await type(wrapper, ' 1234 5678')
    expect(requests.at(-1)).toMatchObject({ path: '/api/auth/verify-code/', body: { challenge, code: '12345678' } })
    expect(useSessionStore().me?.id).toBe(7)
    expect(wrapper.vm.$router.currentRoute.value.name).toBe('home')
    expect(localStorage.getItem('mieszkownik.pending-login')).toBeNull()
  })

  it('says what to do with a wrong one and keeps the field', async () => {
    const { wrapper } = await ask()
    answers.set('POST /api/auth/verify-code/', new Reply(400, { code: 'invalid_code', detail: '' }))
    await type(wrapper, '12345678')
    expect(wrapper.find('[role="alert"]').text()).toContain('Ten kod nie działa.')
    expect(wrapper.find('input[autocomplete="one-time-code"]').exists()).toBe(true)
  })

  it('is still waited for after the phone has closed the app, for 15 minutes', async () => {
    const { challenge } = await ask()
    const reopened = await mountApp(LoginView)
    expect(reopened.text()).toContain('ola@example.com')
    answers.set('POST /api/auth/verify-code/', ME)
    await type(reopened, '12345678')
    expect(requests.at(-1)!.body).toMatchObject({ challenge })

    await ask()
    vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 15 * 60_000)
    expect((await mountApp(LoginView)).find('input[type="email"]').exists()).toBe(true)
    vi.restoreAllMocks()
  })

  it('stays good until another mail has gone out: there is a limit of them', async () => {
    const { wrapper, challenge } = await ask()
    const button = (label: string) => wrapper.findAll('button').find((b) => b.text() === label)!
    await button('Wyślij ponownie albo zmień adres').trigger('click')
    answers.set('POST /api/auth/request-link/', new Reply(429, { code: 'rate_limited', detail: '' }))
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(wrapper.find('[role="alert"]').text()).toContain('Za dużo prób')
    await button('Mam kod z poprzedniej wiadomości').trigger('click')
    answers.set('POST /api/auth/verify-code/', ME)
    await type(wrapper, '12345678')
    expect(requests.at(-1)!.body).toMatchObject({ challenge })
  })

  it('is not needed when the link has logged in the same browser: coming back is enough', async () => {
    const { wrapper } = await ask()
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(wrapper.find('input[autocomplete="one-time-code"]').exists()).toBe(true)
    answers.set('GET /api/auth/me/', ME)
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(wrapper.vm.$router.currentRoute.value.name).toBe('home')
  })

  it('comes with a new account too', async () => {
    answers.set('POST /api/auth/signup/', undefined)
    const pinia = freshPinia()
    useSessionStore().config = { ...CONFIG, allow_public_signup: true }
    const wrapper = await mountApp(SignupView, {}, pinia)
    await wrapper.get('input[autocomplete="given-name"]').setValue('Ola')
    await wrapper.get('input[type="email"]').setValue('ola@example.com')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(wrapper.text()).toContain('Konto założone. Wysłaliśmy na ola@example.com link i kod')
    answers.set('POST /api/auth/verify-code/', ME)
    await type(wrapper, '12345678')
    expect(useSessionStore().me?.id).toBe(7)
  })
})

describe('a link from a mail', () => {
  it.each([
    [400, 'invalid_token', 'Link wygasł albo został już użyty. Poproś o nowy.'],
    [403, 'access_revoked', 'Dostęp do tego mieszkania został odcięty.'],
    [429, 'rate_limited', 'Za dużo prób. Spróbuj za kilka minut.'],
  ])('says it is used up only when it is: %i %s', async (status, code, message) => {
    answers.set('POST /api/auth/verify-token/', new Reply(status, { code, detail: '' }))
    const wrapper = await mountApp(MagicView, {}, undefined, '/auth/magic?token=abc')
    await settle()
    expect(wrapper.find('[role="alert"]').text()).toBe(message)
  })
})

describe('the share panel', () => {
  const share: Schemas['ShareOut'] = {
    id: 5,
    billing_period_id: 3,
    tenancy_id: 2,
    user_id: 7,
    display_name: 'Ola',
    color_hex: '#1D4ED8',
    days_present: 31,
    room_weight_snapshot: '0.2971',
    effective_weight_snapshot: '0.4021',
    excluded_services: [12],
    media_breakdown: { '11': '120.30', '12': '0.00' },
    media_total: '120.30',
    rent_amount: '0.00',
    manual_adjustment: '0.00',
    grand_total: '120.30',
    due_date: '2026-02-09',
    amount_paid: '20.30',
    remaining_amount: '100.00',
    payment_status: 'PARTIAL',
    transfer_title: 'Media 01/2026 - Ola',
    settled_at: null,
    payments: [{ id: 1, amount: '20.30', paid_at: '2026-02-03', payment_method: 'BLIK', note: '', created_at: '2026-02-03T10:00:00Z' }],
  }
  const entry = (id: number, name: string) => ({
    id: id * 10,
    utility_service_id: id,
    utility_service_name: name,
    unit: '',
    tariff_version_id: 1,
    date_from: '2026-01-01',
    date_to: '2026-01-31',
    days_count: 31,
    reading_date: null,
    manual_quantity: null,
    calculated_usage: null,
    calculated_cost_gross: '1.00',
    override_cost_gross: null,
    split_method_override: null,
    readings: [],
    warnings: [],
  })
  const period = {
    id: 3,
    year: 2026,
    month: 1,
    period_type: 'FULL_MONTH',
    date_from: '2026-01-01',
    date_to: '2026-01-31',
    days_in_month: 31,
    reading_date: '2026-02-02',
    include_rent: false,
    published_at: '2026-02-02T10:00:00Z',
    due_date: '2026-02-09',
    label: '01/2026',
    status: 'PUBLISHED',
    notes: '',
    total_gross: '300.00',
    entries: [entry(11, 'Gaz'), entry(12, 'Internet')],
    shares: [share],
    other_shares: [],
    missing_utilities: [],
  } as Schemas['PeriodOut']
  const apartment = {
    bank_account_iban: 'PL61109010140000071219812874',
    bank_recipient_name: 'Jacek R.',
    owner_name: 'Jacek',
    blik_phone: '',
  } as Schemas['ApartmentOut']

  async function mountPanel(owner: boolean, onChanged: () => unknown = () => {}) {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [membership({ is_owner: owner })] }
    session.apartmentId = 1
    return mountApp(SharePanel, { props: { share, period, apartment, onChanged } }, pinia)
  }

  it('shows the breakdown, what is left with the transfer data', async () => {
    const text = (await mountPanel(false)).text().replace(/\u00a0/g, ' ')
    expect(text).toContain('Gaz')
    expect(text).toContain('120,30 zł')
    expect(text).toContain('Internet (wyłączone)')
    expect(text).toContain('Wpłacono 20,30 zł z 120,30 zł')
    expect(text).toContain('PL61 1090 1014 0000 0712 1981 2874')
    expect(text).toContain('Media 01/2026 - Ola')
    const wrapper = await mountPanel(false)
    expect(wrapper.findAll('a').map((a) => a.attributes('href'))).toEqual([
      '/api/shares/5/export-pdf/?lang=pl',
      '/api/shares/5/export-pdf/?lang=en',
    ])
  })

  it('lets only the owner record payments', async () => {
    expect((await mountPanel(false)).text()).not.toContain('Dodaj wpłatę')
    expect((await mountPanel(true)).text()).toContain('Dodaj wpłatę')
  })

  it('keeps the payment button busy until the new amounts are there', async () => {
    let read = () => {}
    const wrapper = await mountPanel(true, () => new Promise<void>((resolve) => (read = resolve)))
    answers.set('POST /api/shares/5/payments/', {})
    const pay = wrapper.findAll('button').find((b) => b.text() === 'Dodaj wpłatę')!
    await wrapper.find('form').trigger('submit')
    await settle()
    expect(pay.attributes('disabled')).toBeDefined()
    read()
    await settle()
    expect(pay.attributes('disabled')).toBeUndefined()
  })

  it('shows a resident the others the owner shares, with rents only when shared', async () => {
    const other = (name: string, rents: boolean): Schemas['OtherShareOut'] => ({
      tenancy_id: name.length,
      user_id: name.length + 10,
      display_name: name,
      color_hex: '#1B4332',
      days_present: 31,
      room_weight_snapshot: '0.3000',
      effective_weight_snapshot: '0.3000',
      excluded_services: [],
      media_breakdown: {},
      media_total: '90.00',
      rent_amount: rents ? '900.00' : null,
      manual_adjustment: rents ? '0.00' : null,
      grand_total: rents ? '990.00' : null,
      amount_paid: rents ? '0.00' : null,
      remaining_amount: rents ? '990.00' : null,
      payment_status: rents ? 'UNPAID' : null,
    })
    async function mountPeriod(rents: boolean) {
      const pinia = freshPinia()
      const session = useSessionStore(pinia)
      session.me = ME
      session.apartmentId = 1
      answers.set('GET /api/apartments/1/billing-periods/3/', { ...period, other_shares: [other('Kamil', rents), other('Jacek', rents)] })
      const { default: PeriodView } = await import('@/views/billing/PeriodView.vue')
      const wrapper = await mountApp(PeriodView, {}, pinia, '/apartments/1/billing/3')
      await settle()
      return wrapper.findAll('section').find((s) => s.find('h2').exists() && s.find('h2').text() === 'Pozostali mieszkańcy')!
    }
    const utilities = await mountPeriod(false)
    expect(utilities.findAll('tbody tr').map((r) => r.find('td').text())).toEqual(['Kamil', 'Jacek'])
    expect(utilities.findAll('th').map((h) => h.text())).toEqual(['Osoba', 'Dni', 'Waga', 'Media'])
    const withRents = (await mountPeriod(true)).text().replace(/\u00a0/g, ' ')
    expect(withRents).toContain('990,00 zł')
  })
})

describe('the bell', () => {
  it('offers a decision only on a waiting swap addressed to me', () => {
    const pinia = freshPinia()
    useSessionStore(pinia).me = ME
    const store = useNotificationsStore(pinia)
    const person = (id: number, name: string) => ({ id, display_name: name, color_hex: '#1B4332' })
    const swap = (id: number, target: number, status: string) => ({
      id,
      apartment_id: 1,
      requester: person(3, 'Kamil'),
      from_user: person(3, 'Kamil'),
      target_user: person(target, 'X'),
      source_assignment_id: 1,
      target_assignment_id: null,
      duty_name: 'Kuchnia',
      week_start: '2026-12-21',
      assigned_date: null,
      status,
      message: '',
      created_at: '',
      applied_at: '',
      responded_at: null,
    })
    store.swaps = [swap(1, 7, 'PENDING'), swap(2, 7, 'ACCEPTED'), swap(3, 9, 'PENDING')]
    const notice = (related: number) => ({ related_object_type: 'cleaning.cleaningswaprequest', related_object_id: related }) as Schemas['NotificationOut']
    expect([1, 2, 3].map((id) => store.pendingSwap(notice(id))?.id)).toEqual([1, undefined, undefined])
  })

  it('loads only the newest five', async () => {
    const pinia = freshPinia()
    useSessionStore(pinia).me = ME
    const store = useNotificationsStore(pinia)
    const notices = [1, 2, 3, 4, 5].map((id) => ({ id, title: `N${id}` }) as Schemas['NotificationOut'])
    answers.set('GET /api/notifications/', { results: notices, next: 'http://localhost/api/notifications/?cursor=abc&page_size=5', previous: null })
    answers.set('GET /api/cleaning-swaps/', [])
    answers.set('GET /api/ownership-transfers/', [])
    await store.load()
    expect(requests.find((r) => r.path.startsWith('/api/notifications/'))?.path).toBe('/api/notifications/?page_size=5')
    expect(store.items.map((n) => n.id)).toEqual([1, 2, 3, 4, 5])
  })

  it('answers an apartment transfer offer addressed to me and reloads my apartments', async () => {
    const pinia = freshPinia()
    useSessionStore(pinia).me = ME
    const store = useNotificationsStore(pinia)
    const offer = (id: number, to: number) =>
      ({ id, apartment_id: 2, apartment_name: 'Loft', from_user_id: 1, from_name: 'Jacek', to_user_id: to, to_name: 'Ola', status: 'PENDING', created_at: '', responded_at: null }) as Schemas['TransferOut']
    store.transfers = [offer(4, 7), offer(5, 9)]
    const notice = (related: number) => ({ related_object_type: 'apartments.ownershiptransfer', related_object_id: related }) as Schemas['NotificationOut']
    expect([4, 5].map((id) => store.canDecide(notice(id)))).toEqual([true, false])
    answers.set('POST /api/ownership-transfers/4/respond/', { ...offer(4, 7), status: 'ACCEPTED' })
    answers.set('GET /api/auth/me/', { ...ME, apartments: [membership({ id: 2, name: 'Loft', is_owner: true })] })
    expect(await store.decide(notice(4), true)).toBe('transfer')
    expect(requests.find((r) => r.path === '/api/ownership-transfers/4/respond/')?.body).toEqual({ accept: true })
    expect(useSessionStore(pinia).me?.apartments[0]?.is_owner).toBe(true)
    expect(store.canDecide(notice(4))).toBe(false)
  })
})

describe('a draft period for the owner', () => {
  it('warns about a reading gap and publishes with the chosen due date', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [membership({ is_owner: true })] }
    session.apartmentId = 1
    const draft = {
      id: 3,
      year: 2026,
      month: 4,
      period_type: 'FULL_MONTH',
      date_from: '2026-04-01',
      date_to: '2026-04-30',
      days_in_month: 30,
      reading_date: '2026-05-02',
      include_rent: false,
      published_at: null,
      due_date: null,
      label: '04/2026',
      status: 'DRAFT',
      notes: '',
      total_gross: '40.00',
      shares: [],
      missing_utilities: ['Woda'],
      entries: [
        {
          id: 30,
          utility_service_id: 1,
          utility_service_name: 'Gaz',
          unit: 'm3',
          tariff_version_id: 1,
          date_from: '2026-04-01',
          date_to: '2026-04-30',
          days_count: 30,
          reading_date: null,
          manual_quantity: null,
          calculated_usage: '10.000',
          calculated_cost_gross: '40.00',
          override_cost_gross: null,
          split_method_override: null,
          readings: [{ id: 1, meter_id: 4, meter_name: 'Gazomierz', value_before: '100.000', value_after: '110.000' }],
          warnings: [{ code: 'reading_gap', meter_id: 4, expected: '96.500', actual: '100.000', tariff_version_id: null }],
        },
        {
          id: 31,
          utility_service_id: 5,
          utility_service_name: 'Prąd',
          unit: 'kWh',
          tariff_version_id: 2,
          date_from: '2026-04-01',
          date_to: '2026-04-30',
          days_count: 30,
          reading_date: null,
          manual_quantity: null,
          calculated_usage: null,
          calculated_cost_gross: null,
          override_cost_gross: null,
          split_method_override: null,
          readings: [],
          warnings: [{ code: 'reading_missing', meter_id: null, expected: null, actual: null, tariff_version_id: null }],
        },
      ],
    }
    const url = '/api/apartments/1/billing-periods/3/'
    answers.set(`GET ${url}`, draft)
    answers.set(`POST ${url}publish/`, { ...draft, status: 'PUBLISHED' })
    const { default: PeriodView } = await import('@/views/billing/PeriodView.vue')
    const wrapper = await mountApp(PeriodView, {}, pinia, '/apartments/1/billing/3')
    await settle()
    expect(wrapper.text()).toContain('Ostatni odczyt licznika to 96,5')
    expect(wrapper.text()).toContain('10 m³') // what was measured, with the unit
    expect(wrapper.text()).toContain('Brak odczytu licznika')
    expect(wrapper.text()).toContain('Bez pozycji w tym okresie: Woda')

    await wrapper.findAll('button').find((b) => b.text() === 'Publikuj')!.trigger('click')
    await settle()
    expect(wrapper.text()).toContain('Bez odczytu licznika: Prąd.')
    await wrapper.find('input[type="date"]').setValue('2026-05-12')
    await wrapper.findAll('form').at(-1)!.trigger('submit')
    await settle()
    expect(requests.find((r) => r.path === `${url}publish/`)?.body).toEqual({ due_date: '2026-05-12', notify: true })
  })

  it('shows no usage for a flat fee and adds up the shares exactly in the footer', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [membership({ is_owner: true })] }
    session.apartmentId = 1
    const share = (id: number, name: string, total: string, left: string) => ({
      id,
      billing_period_id: 4,
      tenancy_id: id,
      user_id: id,
      display_name: name,
      color_hex: id === 1 ? '#1B4332' : '#1D4ED8',
      days_present: 30,
      room_weight_snapshot: '0.5000',
      effective_weight_snapshot: '0.5000',
      excluded_services: [],
      media_breakdown: { '2': total },
      media_total: total,
      rent_amount: '0.00',
      manual_adjustment: '0.00',
      grand_total: total,
      due_date: '2026-05-09',
      amount_paid: '0.00',
      remaining_amount: left,
      payment_status: 'UNPAID',
      transfer_title: '',
      settled_at: null,
      payments: [],
    })
    answers.set('GET /api/apartments/1/billing-periods/4/', {
      id: 4,
      year: 2026,
      month: 4,
      period_type: 'FULL_MONTH',
      date_from: '2026-04-01',
      date_to: '2026-04-30',
      days_in_month: 30,
      reading_date: null,
      include_rent: false,
      published_at: '2026-05-02T10:00:00Z',
      due_date: '2026-05-09',
      label: '04/2026',
      status: 'PUBLISHED',
      notes: '',
      total_gross: '32.41',
      entries: [
        {
          id: 40,
          utility_service_id: 2,
          utility_service_name: 'Śmieci',
          unit: '',
          tariff_version_id: 1,
          date_from: '2026-04-01',
          date_to: '2026-04-30',
          days_count: 30,
          reading_date: null,
          manual_quantity: null,
          calculated_usage: '0.000', // stored for a flat fee, not measured
          calculated_cost_gross: '32.41',
          override_cost_gross: null,
          split_method_override: null,
          readings: [],
          warnings: [],
        },
      ],
      shares: [share(1, 'Jacek', '16.21', '16.21'), share(2, 'Ola', '16.20', '0.10')],
      missing_utilities: [],
    })
    const { default: PeriodView } = await import('@/views/billing/PeriodView.vue')
    const wrapper = await mountApp(PeriodView, {}, pinia, '/apartments/1/billing/4')
    await settle()
    const utility = wrapper.findAll('li').find((li) => li.text().includes('Śmieci'))!
    expect(utility.text().replace(/\u00a0/g, ' ')).not.toMatch(/\b0\b/)
    const footer = wrapper.find('tfoot').text().replace(/\u00a0/g, ' ')
    expect(footer).toContain('Suma')
    expect(footer).toContain('32,41 zł')
    expect(footer).toContain('16,31 zł')
  })
})

describe('a new resident', () => {
  it('gets the room rent when the rent field is left empty (the field is not sent)', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [membership({ is_owner: true })] }
    session.apartmentId = 1
    answers.set('POST /api/apartments/1/tenancies/', {})
    const rooms = [
      { id: 2, name: 'Pokój 2', area_m2: null, cost_weight: '0.2971', auto_weight_from_area: false, base_rent_monthly: '900.00', sort_order: 2, is_active: true },
    ]
    const { default: TenancyDialog } = await import('@/views/settings/TenancyDialog.vue')
    const wrapper = await mountApp(TenancyDialog, { props: { mode: 'create', tenancy: null, rooms, visible: false } }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()
    const rent = wrapper.findAll('input').find((i) => i.attributes('inputmode') === 'decimal')!
    expect(rent.attributes('placeholder')?.replace(/\u00a0/g, ' ')).toBe('puste = czynsz pokoju (900,00 zł)')
    const name = wrapper.findAll('input').find((i) => i.attributes('maxlength') === '80')!
    await name.setValue('Przemek')
    await wrapper.findAll('input').find((i) => i.attributes('maxlength') === '100')!.setValue('Nowak')
    await wrapper.find('input[type="tel"]').setValue('+48 600 100 200')
    await wrapper.find('input[type="email"]').setValue('przemek@example.com')
    await wrapper.find('form').trigger('submit')
    await settle()
    const body = requests.find((r) => r.path === '/api/apartments/1/tenancies/')?.body as Record<string, unknown>
    expect(body).toMatchObject({ room_id: 2, display_name: 'Przemek', last_name: 'Nowak', phone: '+48 600 100 200', email: 'przemek@example.com' })
    expect(body).not.toHaveProperty('monthly_rent')
  })
})

describe('the home page without apartments', () => {
  it('offers a new apartment when the backend allows it (public signup), not otherwise', async () => {
    const { default: HomeView } = await import('@/views/HomeView.vue')
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, apartments: [], can_create_apartment: true }
    let wrapper = await mountApp(HomeView, {}, pinia)
    expect(wrapper.findAll('button').some((b) => b.text() === 'Nowe mieszkanie')).toBe(true)

    session.me = { ...ME, apartments: [], can_create_apartment: false }
    wrapper = await mountApp(HomeView, {}, pinia)
    expect(wrapper.findAll('button').some((b) => b.text() === 'Nowe mieszkanie')).toBe(false)
  })
})

describe('the account panel', () => {
  it('shows the 20-color palette, disables taken colors and updates session color on save', async () => {
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, color_hex: '#2563EB', theme_from_color: false }
    answers.set('GET /api/auth/colors/', [
      { color_hex: '#1B4332', taken_by: 'Jacek' },
      { color_hex: '#2563EB', taken_by: null },
      { color_hex: '#9333EA', taken_by: null },
    ])
    answers.set('PATCH /api/auth/me/', {
      ...ME,
      display_name: 'Ola Nowak',
      color_hex: '#9333EA',
      theme_from_color: false,
    })

    const { default: AccountDialog } = await import('@/components/AccountDialog.vue')
    const wrapper = await mountApp(AccountDialog, { props: { visible: false } }, pinia)
    await wrapper.setProps({ visible: true })
    await settle()

    const takenBtn = wrapper.find('button[aria-label*="Jacek"]')
    expect((takenBtn.element as HTMLButtonElement).disabled).toBe(true)

    await wrapper.find('button[aria-label="#9333EA"]').trigger('click')
    await wrapper.find('input[maxlength="100"]').setValue('Ola Nowak')
    await wrapper.find('form').trigger('submit')
    await settle()

    expect(requests.find((r) => r.path === '/api/auth/me/' && r.method === 'PATCH')?.body).toEqual({
      display_name: 'Ola Nowak',
      preferred_language: 'pl',
      color_hex: '#9333EA',
      theme_from_color: false,
    })
    expect(session.me?.color_hex).toBe('#9333EA')
    expect(session.profileVersion).toBe(1)
  })

  it('previews and saves the optional UI theme toggle from the selected user color', async () => {
    const { applyUserTheme } = await import('@/lib/theme')
    const pinia = freshPinia()
    const session = useSessionStore(pinia)
    session.me = { ...ME, color_hex: '#2563EB', theme_from_color: false }
    answers.set('GET /api/auth/colors/', [
      { color_hex: '#2563EB', taken_by: null },
      { color_hex: '#9333EA', taken_by: null },
    ])
    answers.set('PATCH /api/auth/me/', {
      ...ME,
      color_hex: '#9333EA',
      theme_from_color: true,
    })
    answers.set('POST /api/auth/logout/', {})

    try {
      const { default: AccountDialog } = await import('@/components/AccountDialog.vue')
      const wrapper = await mountApp(AccountDialog, { props: { visible: false } }, pinia)
      await wrapper.setProps({ visible: true })
      await settle()

      expect(document.documentElement.style.getPropertyValue('--color-brand')).toBe('')

      await wrapper.find('button[aria-label="#9333EA"]').trigger('click')
      const checkbox = wrapper.find('input[type="checkbox"]')
      await checkbox.setValue(true)
      await settle()

      expect(document.documentElement.style.getPropertyValue('--color-brand')).toMatch(/^#[0-9a-f]{6}$/)
      expect(document.documentElement.style.getPropertyValue('--color-tint')).toMatch(/^#[0-9a-f]{6}$/)

      await wrapper.find('form').trigger('submit')
      await settle()

      expect(requests.find((r) => r.path === '/api/auth/me/' && r.method === 'PATCH')?.body).toEqual({
        display_name: 'Ola',
        preferred_language: 'pl',
        color_hex: '#9333EA',
        theme_from_color: true,
      })
      expect(session.me?.theme_from_color).toBe(true)
      expect(document.documentElement.style.getPropertyValue('--color-brand')).toMatch(/^#[0-9a-f]{6}$/)

      await session.logout()
      expect(document.documentElement.style.getPropertyValue('--color-brand')).toBe('')
    } finally {
      applyUserTheme(null, false)
    }
  })
})
