<script setup lang="ts">
/**
 * The apartment dashboard (R10 of stage 8, the look from the mockup of stage 13): one request.
 * Two big cards about money, then a coloured tile for every other section this apartment uses, then
 * the last changes. A row divides its width between the cards it has.
 */
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import ApartmentCover from '@/components/ApartmentCover.vue'
import CostBars from '@/components/CostBars.vue'
import DashboardTile from '@/components/DashboardTile.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import PersonInitial from '@/components/PersonInitial.vue'
import StatusTag from '@/components/StatusTag.vue'
import TileArt from '@/components/TileArt.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import WasteName from '@/components/WasteName.vue'
import { isLocale, type Locale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { compare } from '@/lib/decimal'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { ago, day, fixed, longDay, money } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { nearKey } from '@/lib/waste'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'
import PaymentForm from '@/views/billing/PaymentForm.vue'

const { t, locale } = useI18n()
const session = useSessionStore()
const apartment = useApartmentStore()
const lang = computed<Locale>(() => (isLocale(locale.value) ? locale.value : 'pl'))
const base = computed(() => `/apartments/${session.apartmentId}`)

const feedback = useFeedback()
const paying = ref<Schemas['OpenShareOut'] | null>(null)
const board = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/dashboard/', { params: { path: { apartment_id: session.apartmentId! } } })),
)
watch(
  [() => session.apartmentId, () => session.profileVersion],
  ([id], previous) => {
    // Another apartment: skeletons (or its error), never the previous one's amounts
    if (id !== previous?.[0]) {
      board.data.value = undefined
      paying.value = null
    }
    void board.reload()
  },
  { immediate: true },
)

const d = computed(() => board.data.value)
const loading = computed(() => board.loading.value && !d.value)
const names = computed(() => calendarNames(lang.value))

/** "in 3 days", "3 days overdue" for a number of days from today. */
function daysText(left: number): string {
  if (left < 0) return t('dashboard.daysLate', -left)
  return left === 0 ? t('dashboard.dueToday') : t('dashboard.inDays', left)
}
function short(iso: string): string {
  return day(iso).slice(0, 5)
}

// --- Payments (not in a family: nobody pays anybody) ---
const pay = computed(() => d.value?.payments)
const collects = computed(() => typeof pay.value?.to_collect === 'string')
const pays = computed(() => typeof pay.value?.own_due === 'string')
const hidden = computed(() => (pay.value?.open_count ?? 0) - (pay.value?.open?.length ?? 0))
/** A co-manager pays the owner like everybody else; the owner's own share is no debt. */
const owes = computed(() => !session.isOwner && compare(pay.value?.own_due ?? '0', '0') > 0)
type Due = Pick<Schemas['OpenShareOut'], 'label' | 'due_date'>
function isLate(share: Due): boolean {
  return !!share.due_date && share.due_date < d.value!.today
}
function dueText(share: Due): string {
  if (!share.due_date) return share.label
  return `${share.label}, ${t(isLate(share) ? 'dashboard.wasDue' : 'dashboard.due', { date: day(share.due_date) })}`
}
async function paid(shareId: number) {
  if (paying.value?.share_id === shareId) paying.value = null // not a dialog opened since
  await board.reload()
  if (board.error.value) feedback.fail(board.error.value) // the amounts shown are the old ones
}

// --- Utilities ---
const media = computed(() => d.value?.utilities)
const latestName = computed(() => {
  const latest = media.value?.latest
  return latest ? `${names.value.months[latest.month - 1]} ${latest.year}` : ''
})
const change = computed(() => {
  const value = media.value?.change_percent
  if (value === null || value === undefined) return ''
  const sign = compare(value, '0')
  if (sign === 0) return t('dashboard.same')
  return t(sign > 0 ? 'dashboard.more' : 'dashboard.less', { percent: `${fixed(value.replace('-', ''), 1, lang.value)} %` })
})
const bars = computed(() =>
  (media.value?.series ?? []).map((p) => ({
    month: names.value.monthsShort[p.month - 1]!,
    text: `${names.value.months[p.month - 1]}: ${p.cost === null ? t('dashboard.noBillMonth') : money(p.cost, lang.value)}`,
    cost: p.cost,
    short: p.cost === null ? '–' : fixed(p.cost, 0, lang.value),
  })),
)

// --- Shopping ---
const shopping = computed(() => d.value?.expenses)
/** Who buys next; nobody does in a family, where the money of the month comes first. */
const buyer = computed(() => (session.isFamily ? null : shopping.value?.next_user))

// --- Cleaning ---
const cleaning = computed(() => d.value?.cleaning)
const progress = computed(() => {
  const c = cleaning.value
  if (c?.week.is_skipped) return t('dashboard.weekSkipped')
  return c?.current_total ? t('dashboard.doneOf', { done: c.current_done, all: c.current_total }) : t('dashboard.unplanned')
})
const myTurn = computed(() => {
  const duty = cleaning.value?.my_next
  if (!duty) return null
  const thisWeek = duty.week_start === cleaning.value?.week.week_start
  const when = duty.assigned_date ? longDay(duty.assigned_date, lang.value) : thisWeek ? t('dashboard.thisWeek') : t('dashboard.weekOf', { date: short(duty.week_start) })
  return { duty: duty.duty_name, when }
})
const waiting = computed(() =>
  (cleaning.value?.week.assignments ?? [])
    .filter((duty) => duty.status === 'PENDING')
    .map((duty) => `${duty.duty_name} (${duty.users.map((u) => u.display_name).join(', ')})`)
    .join(', '),
)

// --- Waste ---
const waste = computed(() => d.value?.waste)
function pickupDay(date: string): string {
  const key = nearKey(date, d.value!.today)
  return key ? t(key) : longDay(date, lang.value)
}

// --- Maintenance ---
const chore = computed(() => d.value?.maintenance[0])
</script>

<template>
  <div class="flex flex-col gap-4">
    <ApartmentCover v-if="apartment.current" :apartment="apartment.current" />
    <UiSkeleton v-else class="sm:h-52!" height="10rem" />

    <UiAlert v-if="board.error.value && !d" severity="error">
      <div class="flex flex-wrap items-center gap-3">
        <span>{{ t('dashboard.loadFailed') }} {{ errorMessage(board.error.value) }}</span>
        <UiButton size="sm" variant="outline" @click="board.reload">
          {{ t('common.retry') }}
        </UiButton>
      </div>
    </UiAlert>

    <template v-else>
      <div v-if="session.uses('BILLING')" class="grid gap-4 lg:auto-cols-fr lg:grid-flow-col">
        <!-- To pay / to collect -->
        <section v-if="!session.isFamily" class="card flex min-w-0 flex-col p-5">
          <h2 class="text-sm font-semibold">
            {{ collects ? t('dashboard.toCollect') : t('dashboard.toPay') }}
          </h2>
          <UiSkeleton v-if="loading" class="mt-2" height="6rem" />
          <template v-else-if="pay && collects">
            <p class="num text-4xl font-extrabold tracking-tight">
              {{ money(pay.to_collect, lang) }}
            </p>
            <p class="text-sm text-muted">
              <template v-if="!pay.open_count && !owes">
                {{ t('dashboard.allSettled') }}
              </template>
              <template v-else-if="pay.share_count">
                {{ t('dashboard.paidOf', { paid: pay.paid_count, all: pay.share_count }) }}
              </template>
            </p>
            <ul v-if="pay.open?.length" class="mt-4 divide-y divide-line border-y border-line">
              <li v-for="share in pay.open" :key="share.share_id" class="flex items-center gap-3 py-2.5">
                <PersonInitial :name="share.display_name" :color="share.color_hex" />
                <p class="min-w-0 flex-1 leading-tight">
                  <span class="font-semibold">{{ share.display_name }}</span>
                  <span class="num block text-sm" :class="isLate(share) ? 'text-alert' : 'text-muted'">
                    {{ dueText(share) }}
                  </span>
                </p>
                <div class="flex shrink-0 flex-col items-end gap-x-3 gap-y-1.5 sm:flex-row sm:items-center">
                  <span class="num font-semibold">{{ money(share.remaining_amount, lang) }}</span>
                  <UiButton size="sm" :aria-label="`${t('billing.addPayment')}: ${share.display_name}, ${share.label}`" @click="paying = share">
                    {{ t('billing.addPayment') }}
                  </UiButton>
                </div>
              </li>
            </ul>
            <div class="mt-3 flex flex-col items-start gap-1.5 text-sm">
              <p v-if="pay.own_next" class="num flex flex-wrap items-center gap-2">
                <RouterLink :to="`${base}/billing/${pay.own_next.billing_period_id}`" class="font-semibold text-accent underline underline-offset-4 hover:text-brand">
                  {{ t('dashboard.yourDue', { amount: money(pay.own_due, lang) }) }}
                </RouterLink>
                <StatusTag v-if="owes && pay.own_overdue_count" status="OVERDUE" />
              </p>
              <RouterLink v-if="media?.draft" :to="`${base}/billing/${media.draft.id}`" class="font-semibold text-accent underline underline-offset-4 hover:text-brand">
                {{ t('dashboard.draftWaiting', { label: media.draft.label }) }}
              </RouterLink>
              <RouterLink :to="`${base}/billing`" class="font-semibold text-accent underline underline-offset-4 hover:text-brand">
                {{ hidden > 0 ? t('dashboard.restOpen', { n: hidden }) : t('dashboard.allBills') }}
              </RouterLink>
            </div>
          </template>
          <template v-else-if="pay && pays">
            <p class="num text-4xl font-extrabold tracking-tight">
              {{ money(pay.own_due, lang) }}
            </p>
            <template v-if="pay.own_next">
              <p class="text-sm text-muted">
                {{ dueText({ ...pay.own_next, label: t('dashboard.oldest', { label: pay.own_next.label }) }) }}
              </p>
              <p class="mt-2 flex flex-wrap items-center gap-2">
                <StatusTag :status="pay.own_next.payment_status" />
                <StatusTag v-if="pay.own_overdue_count" status="OVERDUE" />
              </p>
              <RouterLink :to="`${base}/billing/${pay.own_next.billing_period_id}`" class="mt-3 self-start text-sm font-semibold text-accent underline underline-offset-4 hover:text-brand">
                {{ t('dashboard.details') }}
              </RouterLink>
            </template>
            <p v-else class="text-sm text-ok">
              {{ t('dashboard.allPaid') }}
            </p>
          </template>
        </section>

        <!-- Utilities -->
        <section class="card-strong relative flex min-h-72 min-w-0 flex-col items-start overflow-hidden p-5">
          <h2 class="text-sm font-semibold">
            {{ latestName ? `${t('dashboard.media')}, ${latestName}` : t('dashboard.media') }}
          </h2>
          <UiSkeleton v-if="loading" class="mt-2 w-2/3! opacity-20" height="6rem" />
          <template v-else>
            <template v-if="media?.latest">
              <p class="num text-4xl font-extrabold tracking-tight">
                {{ money(media.latest.cost, lang) }}
              </p>
              <p class="num text-sm">
                {{ change }}
              </p>
              <CostBars class="mt-4 h-40 w-[calc(100%-6.5rem)] max-w-lg sm:w-[calc(100%-10rem)]" :bars="bars" :label="t('dashboard.chartLabel', { list: bars.map((b) => b.text).join(', ') })" />
            </template>
            <p v-else class="mt-1 mr-32 text-lg font-semibold">
              {{ t('dashboard.noBills') }}
            </p>
            <div class="mt-auto flex flex-wrap gap-x-5 gap-y-1.5 pt-4 pr-28 text-sm sm:pr-36">
              <RouterLink v-if="media?.latest" :to="`${base}/billing/charts`" class="font-semibold underline underline-offset-4 hover:decoration-2">
                {{ t('dashboard.seeCharts') }}
              </RouterLink>
              <RouterLink v-else-if="session.canManage('BILLING') && !media?.draft" :to="`${base}/billing`" class="font-semibold underline underline-offset-4 hover:decoration-2">
                {{ t('dashboard.createBill') }}
              </RouterLink>
              <!-- Without the payments card the waiting draft is here -->
              <RouterLink v-if="session.isFamily && media?.draft" :to="`${base}/billing/${media.draft.id}`" class="font-semibold underline underline-offset-4 hover:decoration-2">
                {{ t('dashboard.draftWaiting', { label: media.draft.label }) }}
              </RouterLink>
            </div>
          </template>
          <TileArt art="lamp" class="pointer-events-none absolute right-0 bottom-0 h-32 w-auto sm:h-44" />
        </section>
      </div>

      <div class="grid gap-4 empty:hidden sm:grid-cols-2 sm:max-xl:[&>:last-child:nth-child(odd)]:col-span-2 xl:auto-cols-fr xl:grid-flow-col xl:grid-cols-none">
        <DashboardTile
          v-if="session.uses('EXPENSES')"
          section="expenses"
          :title="t('dashboard.shopping')"
          :headline="buyer ? t('dashboard.buys', { name: buyer.display_name }) : t('dashboard.month', { amount: money(shopping?.month_spent, lang) })"
          :to="`${base}/expenses`"
          :link="t('dashboard.seeShopping')"
          :loading="loading"
        >
          <p v-if="buyer" class="num">
            {{ t('dashboard.lowest', { amount: money(buyer.total, lang) }) }}
          </p>
          <p class="num">
            <template v-if="buyer">
              {{ t('dashboard.spentMonth', { amount: money(shopping?.month_spent, lang) }) }}<br>
            </template>
            {{ t('dashboard.spentYear', { year: shopping?.billing_year, amount: money(shopping?.year_spent, lang) }) }}
          </p>
        </DashboardTile>

        <DashboardTile
          v-if="session.uses('CLEANING')"
          section="cleaning"
          :title="t('dashboard.cleaning')"
          :headline="!cleaning?.has_duties ? t('dashboard.noDuties') : myTurn ? t('dashboard.yourTurn', { duty: myTurn.duty }) : progress"
          :to="`${base}/cleaning`"
          :link="t('dashboard.seeCleaning')"
          :loading="loading"
        >
          <template v-if="cleaning?.has_duties">
            <p v-if="myTurn" class="first-letter:uppercase">
              {{ myTurn.when }}
            </p>
            <p v-if="myTurn">
              {{ progress }}
            </p>
            <p v-if="waiting">
              {{ t('dashboard.waiting', { list: waiting }) }}
            </p>
            <p v-if="session.canManage('CLEANING') && cleaning.unplanned_weeks">
              {{ t('dashboard.plan', cleaning.unplanned_weeks) }}
            </p>
          </template>
        </DashboardTile>

        <DashboardTile
          v-if="session.uses('WASTE')"
          section="waste"
          :title="t('dashboard.waste')"
          :headline="waste?.days[0] ? pickupDay(waste.days[0].date) : t('dashboard.noPickups')"
          :to="`${base}/waste`"
          :link="t(session.canManage('WASTE') && waste?.ends_soon ? (waste.last_date ? 'dashboard.nextPickups' : 'dashboard.addPickups') : 'dashboard.seeWaste')"
          :loading="loading"
        >
          <template v-for="(w, i) in waste?.days ?? []" :key="w.date">
            <p v-if="i" class="mt-1 text-xs font-semibold first-letter:uppercase">
              {{ pickupDay(w.date) }}
            </p>
            <p class="flex flex-wrap gap-x-4 gap-y-1" :class="i ? '' : 'text-base font-semibold'">
              <WasteName v-for="p in w.pickups" :key="p.id" :fraction="p.fraction" :label="p.label" />
            </p>
          </template>
        </DashboardTile>

        <DashboardTile
          v-if="session.uses('MAINTENANCE')"
          section="maintenance"
          :title="t('dashboard.maintenance')"
          :headline="chore ? chore.name : t('dashboard.noDue')"
          :to="`${base}/maintenance`"
          :link="t('dashboard.seeMaintenance')"
          :loading="loading"
        >
          <template v-if="chore">
            <p class="num first-letter:uppercase">
              {{ daysText(chore.days_left ?? 0) }}, {{ day(chore.next_due_date) }}
            </p>
            <StatusTag v-if="chore.state !== 'OK'" :status="chore.state" />
            <p v-for="item in d?.maintenance.slice(1)" :key="item.id" class="num">
              {{ item.name }}, {{ daysText(item.days_left ?? 0) }}
            </p>
          </template>
        </DashboardTile>
      </div>

      <!-- Activity: each entry leads to its section -->
      <section class="card p-5">
        <h2 class="mb-2 font-semibold">
          {{ t('dashboard.activity') }}
        </h2>
        <UiSkeleton v-if="loading" height="6rem" />
        <p v-else-if="!d?.activity.length" class="text-sm text-muted">
          {{ t('dashboard.noActivity') }}
        </p>
        <ol v-else class="flex flex-col divide-y divide-line text-sm">
          <li v-for="entry in d.activity" :key="entry.id">
            <RouterLink
              :to="`${base}/${entry.module === 'MAINTENANCE' ? 'maintenance' : 'expenses'}`"
              class="flex flex-wrap items-center gap-x-2 gap-y-0.5 rounded-md py-2 hover:bg-canvas"
            >
              <PersonBadge :name="entry.actor_name" :color="entry.actor_color" bold />
              <span class="text-muted">{{ t(`nav.${entry.module === 'MAINTENANCE' ? 'maintenance' : 'expenses'}`) }}</span>
              <span>{{ t(`audit.action.${entry.action}`) }} {{ entry.object_label }}</span>
              <span class="ml-auto text-xs text-muted">{{ ago(entry.created_at, lang) }}</span>
            </RouterLink>
          </li>
        </ol>
      </section>
    </template>

    <UiDialog
      :visible="paying !== null"
      :header="paying ? t('dashboard.paymentOf', { name: paying.display_name, label: paying.label }) : ''"
      width="sm"
      @update:visible="paying = null"
    >
      <PaymentForm v-if="paying" :share-id="paying.share_id" :remaining="paying.remaining_amount" :on-saved="paid" />
    </UiDialog>
  </div>
</template>
