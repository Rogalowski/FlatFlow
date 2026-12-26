/** Stage 13: what a family, flatmates and a rental see, and the modules of an apartment. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import NewApartmentDialog from '@/components/NewApartmentDialog.vue'
import { roleKey } from '@/navigation'
import { router } from '@/router'
import { useOverlayStore } from '@/stores/overlays'
import { useSessionStore, type Membership, type Module } from '@/stores/session'
import { ME, membership, signIn } from '@/test/fixtures'
import { freshPinia, mountApp, settle } from '@/test/mount'
import { answers, Reply, requests } from '@/test/setup'
import PeriodView from '@/views/billing/PeriodView.vue'
import ExpensesView from '@/views/ExpensesView.vue'
import ReportsView from '@/views/ReportsView.vue'
import ApartmentForm from '@/views/settings/ApartmentForm.vue'
import TenancyDialog from '@/views/settings/TenancyDialog.vue'
import TransferPanel from '@/views/settings/TransferPanel.vue'

const ROOMS = [{ id: 2, name: 'Dom', is_active: true, base_rent_monthly: null }] as Schemas['RoomOut'][]
const PLAIN = (text: string) => text.replace(/\u00a0/g, ' ')

async function open(kind: Membership['kind'], mode: 'create' | 'edit' | 'remove', tenancy: Partial<Schemas['TenancyOut']> | null = null, modules = membership().modules) {
  const pinia = freshPinia()
  signIn(pinia, true, { kind, modules })
  answers.set('POST /api/apartments/1/tenancies/', {})
  answers.set('PATCH /api/apartments/1/tenancies/5/', {})
  const props = { mode, tenancy: tenancy as Schemas['TenancyOut'] | null, rooms: ROOMS, visible: false }
  const wrapper = await mountApp(TenancyDialog, { props }, pinia)
  await wrapper.setProps({ visible: true })
  await settle()
  return wrapper
}

const child: Partial<Schemas['TenancyOut']> = {
  id: 5, room_id: 2, user_id: 9, display_name: 'Zosja', email: null, role: 'TENANT', status: 'ACTIVE',
  has_account: false, manages: [], account_removed: false, start_date: '2026-01-01', end_date: null, monthly_rent: null,
}

beforeEach(() => {
  answers.clear()
  requests.length = 0
})

// Vue drops events older than their listener: the clock stays put until the test is over
afterEach(() => {
  vi.useRealTimers()
})

describe('a new apartment', () => {
  it('is created for a family with the modules left on, then its people come next', async () => {
    const pinia = freshPinia()
    useSessionStore(pinia).me = { ...ME, apartments: [] }
    answers.set('POST /api/apartments/', { id: 4, kind: 'FAMILY' })
    answers.set('GET /api/auth/me/', { ...ME, apartments: [membership({ id: 4, is_owner: true, kind: 'FAMILY' })] })
    const wrapper = await mountApp(NewApartmentDialog, { props: { visible: true } }, pinia)
    await settle()
    const boxes = wrapper.findAll<HTMLInputElement>('input[type="checkbox"]')
    expect(boxes.map((b) => b.element.checked)).toEqual([true, true, true, true, true])
    const create = () => wrapper.get('button[type="submit"]')

    for (const box of boxes) await box.setValue(false)
    expect(wrapper.text()).toContain('Zaznacz co najmniej jedną rzecz.')
    expect(create().attributes('disabled')).toBeDefined()

    await boxes[1]!.setValue(true)
    await boxes[4]!.setValue(true)
    await wrapper.get('input[maxlength="120"]').setValue('Dom')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.find((r) => r.method === 'POST')?.body).toEqual({ name: 'Dom', address: '', kind: 'FAMILY', modules: ['EXPENSES', 'WASTE'] })
    expect(wrapper.vm.$route.fullPath).toBe('/apartments/4/settings?tab=tenants')
  })
})

describe('the settings', () => {
  const apartment = {
    id: 1, name: 'Dom', address: '', kind: 'RENTAL', modules: ['BILLING'], billing_day: 2, default_payment_due_days: 7,
    rent_proration_mode: 'BY_MONTH_DAYS', theme_preset: 'LOFT', bank_account_iban: '', bank_recipient_name: 'Jacek',
    blik_phone: '', transfer_title_template: 'Media', residents_see: 'NONE', cover_image_url: null,
  } as unknown as Schemas['ApartmentOut']

  it('a photo over 5 MB is refused in the browser, with the reason', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'RENTAL' })
    const wrapper = await mountApp(ApartmentForm, { props: { apartment } }, pinia)
    const input = wrapper.get('input[type="file"]')
    const photo = new File([new Uint8Array(5 * 1024 * 1024 + 1)], 'big.jpg', { type: 'image/jpeg' })
    Object.defineProperty(input.element, 'files', { value: [photo] })
    await input.trigger('change')
    await settle()
    expect(requests).toEqual([])
    expect(useOverlayStore(pinia).toasts.map((m) => m.text)).toEqual(['Zdjęcie jest za duże (maks. 5 MB).'])
  })

  it('a half-typed account number, hidden by the change to a family, does not stop the save', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'RENTAL' })
    answers.set('PATCH /api/apartments/1/', { ...apartment, kind: 'FAMILY' })
    answers.set('GET /api/auth/me/', { ...ME, apartments: [membership({ id: 1, is_owner: true, kind: 'FAMILY' })] })
    const wrapper = await mountApp(ApartmentForm, { props: { apartment } }, pinia)
    await wrapper.get('input[maxlength="40"]').setValue('PL12')
    await wrapper.get('input[type="radio"][value="FAMILY"]').setValue(true)
    expect(wrapper.find('input[maxlength="40"]').exists()).toBe(false)
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.find((r) => r.method === 'PATCH')?.body).toMatchObject({ kind: 'FAMILY', bank_account_iban: '', bank_recipient_name: 'Jacek' })
  })
})

describe('new payment details', () => {
  const CHANGE = 'PATCH /api/apartments/1/'
  const old = {
    id: 1, name: 'Dom', address: '', kind: 'RENTAL', modules: ['BILLING'], billing_day: 2, default_payment_due_days: 7,
    rent_proration_mode: 'BY_MONTH_DAYS', theme_preset: 'LOFT', bank_account_iban: 'PL61109010140000071219812874',
    bank_recipient_name: 'Jacek', blik_phone: '', transfer_title_template: '', residents_see: 'NONE', cover_image_url: null,
  } as unknown as Schemas['ApartmentOut']
  const account = 'PL27114020040000300201355387'

  it('are saved with the code from the mail, together with the other settings', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'RENTAL' })
    answers.set(CHANGE, new Reply(409, { code: 'payment_code_required', detail: '' }))
    answers.set('POST /api/apartments/1/payment-code/', undefined)
    answers.set('GET /api/auth/me/', ME)
    const wrapper = await mountApp(ApartmentForm, { props: { apartment: old } }, pinia)
    await wrapper.get('input[maxlength="40"]').setValue('PL27 1140 2004 0000 3002 0135 5387')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.map((r) => r.method)).toEqual(['PATCH', 'POST'])
    expect(requests[1]!.body).toEqual({ bank_account_iban: account, bank_recipient_name: 'Jacek', blik_phone: '' })
    const dialog = wrapper.get('dialog')
    expect(dialog.text()).toContain(`Kod wysłaliśmy na ${ME.email}.`)
    expect(useOverlayStore(pinia).toasts).toEqual([])

    answers.set(CHANGE, new Reply(400, { code: 'invalid_code', detail: '' }))
    await dialog.get('#mail-code').setValue('1234 5678')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(dialog.text()).toContain('Po 15 minutach albo 5 błędnych próbach wyślij nowy kod.')

    answers.set(CHANGE, { ...old, bank_account_iban: account })
    await dialog.get('form').trigger('submit')
    await settle()
    expect(requests.filter((r) => r.method === 'PATCH').at(-1)!.body).toMatchObject({ name: 'Dom', bank_account_iban: account, payment_code: '12345678' })
    expect(wrapper.find('#mail-code').exists()).toBe(false)
    expect(useOverlayStore(pinia).toasts.map((m) => m.text)).toEqual(['Zapisano'])
  })

  it('saved with a code, but the account did not load again: the page says so', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'RENTAL' })
    answers.set(CHANGE, new Reply(409, { code: 'payment_code_required', detail: '' }))
    answers.set('POST /api/apartments/1/payment-code/', undefined)
    answers.set('GET /api/auth/me/', new Reply(500, { code: 'server_error', detail: '' }))
    const wrapper = await mountApp(ApartmentForm, { props: { apartment: old } }, pinia)
    await wrapper.get('input[maxlength="40"]').setValue(account)
    await wrapper.get('form').trigger('submit')
    await settle()
    answers.set(CHANGE, { ...old, bank_account_iban: account })
    await wrapper.get('#mail-code').setValue('12345678')
    await wrapper.get('dialog form').trigger('submit')
    await settle()
    expect(useOverlayStore(pinia).toasts).toHaveLength(1)
    expect(useOverlayStore(pinia).toasts[0]!.text).not.toBe('Zapisano')
  })
})

describe('handing the apartment over', () => {
  it('goes out only with the code from the mail', async () => {
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'RENTAL' })
    answers.set('GET /api/ownership-transfers/', [])
    answers.set('POST /api/apartments/1/transfer-code/', undefined)
    answers.set('POST /api/apartments/1/transfer/', new Reply(201, {}))
    const wrapper = await mountApp(TransferPanel, { props: { apartmentName: 'Dom' } }, pinia)
    await settle()
    await wrapper.get('input[type="email"]').setValue(' jan@example.com ')
    await wrapper.get('input[maxlength="100"]').setValue('Jan')
    await wrapper.get('form').trigger('submit')
    await settle()
    const posts = () => requests.filter((r) => r.method === 'POST')
    expect(posts().map((r) => [r.path, r.body])).toEqual([['/api/apartments/1/transfer-code/', { email: 'jan@example.com' }]])
    const dialog = wrapper.get('dialog')
    expect(dialog.text()).toContain('Zaproponować przekazanie mieszkania Dom osobie jan@example.com?')
    await dialog.get('#mail-code').setValue('1234 5678')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(posts().at(-1)).toMatchObject({
      path: '/api/apartments/1/transfer/',
      body: { email: 'jan@example.com', display_name: 'Jan', preferred_language: 'pl', code: '12345678' },
    })
    expect(wrapper.find('#mail-code').exists()).toBe(false)
    expect(useOverlayStore(pinia).toasts.map((m) => m.text)).toEqual(['Propozycja wysłana'])
  })
})

describe('the people of a home', () => {
  it('a child joins a family by the first name alone, from 1 January', async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 23, 12), toFake: ['Date'] })
    const wrapper = await open('FAMILY', 'create')
    expect(wrapper.text()).toContain('Dodaj domownika')
    for (const absent of ['Pokój', 'Nazwisko', 'Telefon', 'czynsz', 'Współprowadzący', 'zaproszenie e-mailem']) {
      expect(wrapper.text()).not.toContain(absent)
    }
    await wrapper.get('input[maxlength="80"]').setValue('Zosia')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ room_id: 2, display_name: 'Zosia', email: null, last_name: null, phone: null, start_date: '2026-01-01', manages: [] })
  })

  it('with an address the person may also help to run the home', async () => {
    const wrapper = await open('FAMILY', 'create')
    await wrapper.get('input[maxlength="80"]').setValue('Ania')
    await wrapper.get('input[type="email"]').setValue('ania@example.com')
    // Nothing is picked for the owner: every part is a decision
    expect(wrapper.findAll<HTMLInputElement>('fieldset input').map((i) => i.element.checked)).toEqual([false, false, false, false, false])
    await wrapper.get('input[value="WASTE"]').setValue(true)
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ email: 'ania@example.com', manages: ['WASTE'], send_invite: true })
  })

  it('a person without an account gets a corrected name and an address later', async () => {
    const wrapper = await open('FAMILY', 'edit', child)
    await wrapper.get('input[maxlength="80"]').setValue('Zosia')
    await wrapper.get('input[type="email"]').setValue('zosia@example.com')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).toEqual({ start_date: '2026-01-01', end_date: null, display_name: 'Zosia', email: 'zosia@example.com' })
  })

  it('until a person joins, the owner corrects what he typed in; only the changes are sent', async () => {
    const ola = { ...child, display_name: 'Ola', last_name: 'Lis', phone: '+48600100200', email: 'ola@exmaple.com', invited: true }
    const wrapper = await open('RENTAL', 'edit', ola)
    expect(wrapper.text()).toContain('Ta osoba nie przyjęła jeszcze zaproszenia')
    const email = wrapper.get('input[type="email"]')
    expect(email.attributes('required')).toBeDefined()
    await email.setValue('ola@example.com')
    await wrapper.get('input[type="tel"]').setValue('+48600100201')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).toEqual({ start_date: '2026-01-01', end_date: null, monthly_rent: null, email: 'ola@example.com', phone: '+48600100201' })
    expect((await open('RENTAL', 'remove', ola)).text()).toContain('Odetnij dostęp')
  })

  it('the parts of a co-manager are sent only when changed, and only those in use are shown', async () => {
    const ola = { ...child, display_name: 'Ola', email: 'ola@example.com', has_account: true, manages: ['CLEANING', 'WASTE'] as Module[] }
    const wrapper = await open('SHARED', 'edit', ola, ['BILLING', 'CLEANING'])
    expect(wrapper.findAll<HTMLInputElement>('fieldset input').map((i) => [i.element.value, i.element.checked])).toEqual([['BILLING', false], ['CLEANING', true]])
    expect(wrapper.text()).toContain('Widzi rozliczenia wszystkich osób')
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).not.toHaveProperty('manages')

    await wrapper.setProps({ visible: false })
    await wrapper.setProps({ visible: true })
    await wrapper.get('input[value="CLEANING"]').setValue(false)
    await wrapper.get('form').trigger('submit')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ manages: [] })
  })

  it('a stay that is over has no role to give', async () => {
    const ola = { ...child, display_name: 'Ola', email: 'ola@example.com', has_account: true, manages: ['WASTE'] as Module[] }
    expect((await open('SHARED', 'edit', ola)).text()).toContain('Współprowadzący')
    expect((await open('SHARED', 'edit', { ...ola, status: 'ARCHIVED' })).text()).not.toContain('Współprowadzący')
  })

  it('nobody is cut off who has no account', async () => {
    const wrapper = await open('FAMILY', 'remove', child)
    expect(wrapper.text()).not.toContain('Odetnij dostęp')
  })

  it('flatmates need an address but no last name; a tenant of a rental needs all of it', async () => {
    const shared = await open('SHARED', 'create')
    expect(shared.get('input[type="email"]').attributes('required')).toBeDefined()
    expect(shared.text()).not.toContain('Nazwisko')
    const rental = await open('RENTAL', 'create')
    expect(rental.get('input[type="tel"]').attributes('required')).toBeDefined()
    expect(rental.text()).not.toContain('Współprowadzący')
    // The owner of the rental moving in gives only the address
    await rental.get('input[type="email"]').setValue(ME.email)
    expect(rental.get('input[type="tel"]').attributes('required')).toBeUndefined()
  })
})

describe('the bills and the shopping of a family', () => {
  it('a month has costs only, and publishing asks for no payment date', async () => {
    const url = '/api/apartments/1/billing-periods/3/'
    answers.set(`GET ${url}`, {
      id: 3, year: 2026, month: 4, label: '04/2026', period_type: 'FULL_MONTH', status: 'DRAFT', date_from: '2026-04-01', date_to: '2026-04-30',
      reading_date: null, due_date: null, include_rent: false, notes: '', total_gross: '40.00', missing_utilities: [], shares: [],
      entries: [{ id: 30, utility_service_name: 'Gaz', unit: 'm3', readings: [], warnings: [], calculated_usage: null, manual_quantity: null, calculated_cost_gross: '40.00', override_cost_gross: null }],
    })
    answers.set(`POST ${url}publish/`, {})
    const pinia = freshPinia()
    // A co-manager: no owner, but may edit
    signIn(pinia, false, { kind: 'FAMILY', manages: ['BILLING'] })
    const wrapper = await mountApp(PeriodView, {}, pinia, '/apartments/1/billing/3')
    await settle()
    expect(PLAIN(wrapper.text())).toContain('40,00 zł')
    expect(wrapper.text()).not.toContain('Termin płatności')
    expect(wrapper.text()).not.toContain('Podział na osoby')
    await wrapper.findAll('button').find((b) => b.text() === 'Publikuj')!.trigger('click')
    await settle()
    expect(wrapper.text()).toContain('Miesiąc zobaczą wszyscy domownicy')
    expect(wrapper.find('input[type="date"]').exists()).toBe(false)
    await wrapper.findAll('form').at(-1)!.trigger('submit')
    await settle()
    expect(requests.some((r) => r.path === `${url}publish/`)).toBe(true)
  })

  it('shopping has no queue: who spent how much, without those who bought nothing', async () => {
    answers.set('GET /api/apartments/1/expenses/summary/', {
      billing_year: 2026, closed: false, total: '12.50', next_user_id: 9,
      residents: [
        { user_id: 7, display_name: 'Ola', color_hex: '#2563EB', total: '12.50', is_next: false },
        { user_id: 9, display_name: 'Zosia', color_hex: '#1B4332', total: '0.00', is_next: true },
      ],
    })
    answers.set('GET /api/apartments/1/expenses/', [])
    const pinia = freshPinia()
    signIn(pinia, true, { kind: 'FAMILY' })
    const wrapper = await mountApp(ExpensesView, {}, pinia)
    await settle()
    expect(wrapper.text()).toMatch(/Wydatki \d{4}/)
    for (const absent of ['kupuje teraz', 'Zosia', 'Zamknij rok']) expect(wrapper.text()).not.toContain(absent)
  })
})

describe('the modules', () => {
  it('a report covers the one part in use, without asking which', async () => {
    const pinia = freshPinia()
    signIn(pinia, false, { modules: ['EXPENSES', 'WASTE'] })
    const wrapper = await mountApp(ReportsView, {}, pinia, '/apartments/1/reports?year=2026&month=8')
    expect(wrapper.text()).not.toContain('Zakres')
    expect(wrapper.get('a').attributes('href')).toContain('scope=expenses')
  })

  it('a link to a section switched off, or not for me, leads to the dashboard', async () => {
    const pinia = freshPinia()
    signIn(pinia, false, { manages: ['EXPENSES'], kind: 'FAMILY', modules: ['EXPENSES'] })
    useSessionStore(pinia).loaded = true
    for (const [path, name] of [
      ['/apartments/1/billing/tariffs', 'dashboard'],
      ['/apartments/1/cleaning', 'dashboard'],
      ['/apartments/1/settings', 'dashboard'],
      ['/apartments/1/reports', 'reports'],
      ['/apartments/1/expenses', 'expenses'],
    ] as const) {
      await router.push(path)
      expect(router.currentRoute.value.name, path).toBe(name)
    }
  })

  it('names the roles after the kind of the apartment', () => {
    const keys = (['RENTAL', 'SHARED', 'FAMILY'] as const).map((kind) =>
      [{ is_owner: true }, { manages: ['WASTE' as const] }, {}].map((fields) => roleKey(membership({ ...fields, kind }))),
    )
    expect(keys).toEqual([
      ['shell.owner', 'shell.resident', 'shell.resident'],
      ['shell.lead', 'shell.coLead', 'shell.resident'],
      ['shell.lead', 'shell.coLead', 'shell.member'],
    ])
  })
})
