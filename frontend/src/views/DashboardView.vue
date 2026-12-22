<script setup lang="ts">
/**
 * The apartment dashboard (R10 of stage 8, mockup in its design.md): one request. The tiles
 * follow what is urgent on a phone (DOM order); `sm:order-*` / `xl:order-*` lay them out in
 * two columns on a tablet and three from `xl` (the side bar leaves too little room at `lg`).
 */
import { BarElement, CategoryScale, Chart as ChartJS, LinearScale, Tooltip, type ChartData, type ChartOptions } from 'chart.js'
import { CalendarDays, CreditCard, History, ShoppingCart, Wrench, Zap } from '@lucide/vue'
import { computed, watch } from 'vue'
import { Bar } from 'vue-chartjs'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import ApartmentCover from '@/components/ApartmentCover.vue'
import DashboardTile from '@/components/DashboardTile.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { isLocale, type Locale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import '@/lib/chart'
import { compare } from '@/lib/decimal'
import { errorMessage } from '@/lib/feedback'
import { ago, day, fixed, money } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

ChartJS.register(BarElement, CategoryScale, LinearScale, Tooltip)

type Assignment = Schemas['AssignmentOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const apartment = useApartmentStore()
const lang = computed<Locale>(() => (isLocale(locale.value) ? locale.value : 'pl'))
const base = computed(() => `/apartments/${session.apartmentId}`)

const board = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/dashboard/', { params: { path: { apartment_id: session.apartmentId! } } })),
)
watch(
  [() => session.apartmentId, () => session.profileVersion],
  ([id], previous) => {
    // Another apartment: skeletons (or its error), never the previous one's amounts
    if (id !== previous?.[0]) board.data.value = undefined
    void board.reload()
  },
  { immediate: true },
)

const d = computed(() => board.data.value)
const loading = computed(() => board.loading.value && !d.value)
const names = computed(() => calendarNames(lang.value))

// --- Utilities ---
const media = computed(() => d.value?.utilities)
const latestName = computed(() => {
  const latest = media.value?.latest
  return latest ? `${names.value.months[latest.month - 1]} ${latest.year}` : ''
})
const change = computed(() => {
  const value = media.value?.change_percent
  if (value === null || value === undefined) return null
  const sign = compare(value, '0')
  const text = `${fixed(value.replace('-', ''), 1, lang.value)} %`
  return { sign, text: sign > 0 ? `+${text}` : sign < 0 ? `−${text}` : text }
})
// Chart.js needs numbers: the amounts become floats only to be drawn (design F4)
const chartData = computed<ChartData<'bar'>>(() => {
  const series = media.value?.series ?? []
  return {
    labels: series.map((p) => names.value.monthsShort[p.month - 1]),
    datasets: [
      {
        data: series.map((p) => (p.cost === null ? null : Number(p.cost))),
        backgroundColor: series.map((_, i) => (i === series.length - 1 ? '#1B4332' : '#A3CDB7')),
        borderRadius: 4,
      },
    ],
  }
})
const chartOptions = computed<ChartOptions<'bar'>>(() => ({
  responsive: true,
  maintainAspectRatio: false,
  plugins: { tooltip: { callbacks: { label: (item) => money(String(item.raw), lang.value) } } },
  scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { maxTicksLimit: 4 } } },
}))
/** The chart in words for a screen reader. */
const chartText = computed(() =>
  t('dashboard.chartLabel', {
    list: (media.value?.series ?? [])
      .map((p) => `${names.value.months[p.month - 1]}: ${p.cost === null ? t('dashboard.noBillMonth') : money(p.cost, lang.value)}`)
      .join(', '),
  }),
)

// --- Payments ---
const pay = computed(() => d.value?.payments)
const collects = computed(() => pay.value?.to_collect !== null && pay.value?.to_collect !== undefined)
const pays = computed(() => pay.value?.own_due !== null && pay.value?.own_due !== undefined)

// --- Shopping ---
const shopping = computed(() => d.value?.expenses)
const top = computed(() => Math.max(0, ...(shopping.value?.ranking ?? []).map((r) => Number(r.total))))
function bar(total: string): string {
  return top.value > 0 ? `${(Math.max(0, Number(total)) / top.value) * 100}%` : '0%'
}

// --- Cleaning ---
const cleaning = computed(() => d.value?.cleaning)
function short(iso: string): string {
  return day(iso).slice(0, 5)
}
function isMine(duty: Assignment): boolean {
  return duty.users.some((u) => u.id === session.me?.id)
}
const nextTurn = computed(() => {
  const duty = cleaning.value?.my_next
  if (!duty) return null
  const thisWeek = duty.week_start === cleaning.value?.weeks[0]?.week_start
  const when = duty.assigned_date ? day(duty.assigned_date) : thisWeek ? t('dashboard.thisWeek') : t('dashboard.weekOf', { date: short(duty.week_start) })
  return `${duty.duty_name} · ${when}`
})
const current = computed(() => cleaning.value?.weeks[0])

// --- Maintenance ---
function dueText(item: Schemas['ItemOut']): string {
  if (item.days_left === null) return ''
  if (item.days_left < 0) return t('dashboard.daysLate', Math.abs(item.days_left))
  if (item.days_left === 0) return t('dashboard.dueToday')
  return t('dashboard.inDays', item.days_left)
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ApartmentCover v-if="apartment.current" :apartment="apartment.current" />
    <UiSkeleton v-else class="sm:h-64!" height="12rem" />

    <UiAlert v-if="board.error.value && !d" severity="error">
      <div class="flex flex-wrap items-center gap-3">
        <span>{{ t('dashboard.loadFailed') }} {{ errorMessage(board.error.value) }}</span>
        <UiButton size="sm" variant="outline" @click="board.reload">
          {{ t('common.retry') }}
        </UiButton>
      </div>
    </UiAlert>

    <div v-else class="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
      <!-- To pay / to collect -->
      <DashboardTile
        class="sm:order-1 xl:order-2"
        :title="collects ? t('dashboard.toCollect') : t('dashboard.toPay')"
        :icon="CreditCard"
        :to="`${base}/billing`"
        :loading="loading"
        :error="null"
        strong
      >
        <template v-if="pay && collects">
          <p class="num mb-1 text-4xl font-bold tracking-tight">
            {{ money(pay.to_collect, lang) }}
          </p>
          <p v-if="pay.share_count" class="text-sm text-muted">
            {{ t('dashboard.paidOf', { paid: pay.paid_count, all: pay.share_count }) }}
          </p>
          <p v-if="pay.overdue_count" class="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <StatusTag status="OVERDUE" />
            <span class="num">{{ t('dashboard.overdueShares', { n: pay.overdue_count, amount: money(pay.overdue_amount, lang) }) }}</span>
          </p>
          <p v-else-if="compare(pay.to_collect ?? '0', '0') === 0" class="text-sm text-sage">
            {{ t('dashboard.allSettled') }}
          </p>
          <p v-if="d?.utilities.draft" class="mt-2 text-sm">
            <RouterLink :to="`${base}/billing/${d.utilities.draft.id}`" class="text-sage hover:text-forest">
              {{ t('dashboard.draftWaiting', { label: d.utilities.draft.label }) }}
            </RouterLink>
          </p>
          <p v-if="pays && compare(pay.own_due ?? '0', '0') > 0" class="num mt-2 border-t border-line pt-2 text-sm">
            {{ t('dashboard.yourDue', { amount: money(pay.own_due, lang) }) }}
          </p>
        </template>
        <template v-else-if="pay && pays">
          <p class="num mb-1 text-4xl font-bold tracking-tight">
            {{ money(pay.own_due, lang) }}
          </p>
          <template v-if="pay.own_next">
            <p class="text-sm text-muted">
              {{ t('dashboard.oldest', { label: pay.own_next.label }) }} · {{ t('dashboard.due', { date: day(pay.own_next.due_date) }) }}
            </p>
            <p class="mt-2 flex flex-wrap items-center gap-2">
              <StatusTag :status="pay.own_next.payment_status" />
              <StatusTag v-if="pay.own_overdue_count" status="OVERDUE" />
            </p>
            <RouterLink :to="`${base}/billing/${pay.own_next.billing_period_id}`" class="mt-2 inline-block text-sm font-medium text-sage hover:text-forest">
              {{ t('dashboard.details') }}
            </RouterLink>
          </template>
          <p v-else class="text-sm text-sage">
            {{ t('dashboard.allPaid') }}
          </p>
        </template>
      </DashboardTile>

      <!-- Cleaning -->
      <DashboardTile
        class="sm:order-3 sm:col-span-2 xl:order-3"
        :title="t('dashboard.cleaning')"
        :icon="CalendarDays"
        :to="`${base}/cleaning`"
        :loading="loading"
        :error="null"
      >
        <template v-if="cleaning">
          <p v-if="!cleaning.has_duties" class="text-sm text-muted">
            {{ t('dashboard.noDuties') }}
          </p>
          <template v-else>
            <p class="font-semibold text-forest">
              {{ nextTurn ? t('dashboard.yourTurn', { duty: nextTurn }) : t('dashboard.noTurn') }}
            </p>
            <p v-if="current?.is_skipped" class="text-sm text-muted">
              {{ t('dashboard.weekSkipped') }}
            </p>
            <p v-else-if="cleaning.current_total" class="text-sm text-muted">
              {{ t('dashboard.thisWeekDone', { done: cleaning.current_done, all: cleaning.current_total }) }}
            </p>
            <ul class="mt-3 flex flex-col divide-y divide-line text-sm">
              <li v-for="w in cleaning.weeks" :key="w.week_start" class="flex flex-wrap items-baseline gap-x-3 gap-y-1 py-1.5">
                <span class="num w-24 shrink-0 text-xs font-semibold text-muted">{{ short(w.week_start) }}–{{ short(w.week_end) }}</span>
                <span v-if="w.is_skipped" class="text-muted">{{ t('dashboard.weekSkipped') }}</span>
                <span v-else-if="!w.planned" class="text-muted">{{ t('dashboard.unplanned') }}</span>
                <span
                  v-for="duty in w.assignments"
                  :key="duty.id"
                  class="inline-flex flex-wrap items-center gap-x-1.5"
                  :class="isMine(duty) ? 'font-semibold text-forest' : ''"
                >
                  {{ duty.duty_name }}<template v-if="duty.assigned_date"> ({{ short(duty.assigned_date) }})</template>
                  <PersonBadge v-for="u in duty.users" :key="u.id" :name="u.display_name" :color="u.color_hex" />
                  <StatusTag v-if="duty.status === 'DONE'" status="DONE" />
                </span>
              </li>
            </ul>
            <RouterLink
              v-if="d?.is_owner && cleaning.unplanned_weeks"
              :to="`${base}/cleaning`"
              class="mt-3 inline-flex rounded-lg border border-line px-3 py-1.5 text-sm font-medium text-sage hover:bg-leaf"
            >
              {{ t('dashboard.plan', cleaning.unplanned_weeks) }}
            </RouterLink>
          </template>
        </template>
      </DashboardTile>

      <!-- Utilities -->
      <DashboardTile
        class="sm:order-4 sm:col-span-2 xl:order-1"
        :title="t('dashboard.media')"
        :icon="Zap"
        :to="`${base}/billing/charts`"
        :loading="loading"
        :error="null"
      >
        <template v-if="media?.latest">
          <p class="text-sm text-muted">
            {{ latestName }}
          </p>
          <p class="flex flex-wrap items-baseline gap-x-3">
            <span class="num text-3xl font-bold tracking-tight">{{ money(media.latest.cost, lang) }}</span>
            <span v-if="change" class="num text-sm">
              <span v-if="change.sign" :class="change.sign > 0 ? 'text-warn' : 'text-sage'" aria-hidden="true">{{ change.sign > 0 ? '▲' : '▼' }}</span>
              {{ change.text }} {{ t('dashboard.vsPrevious') }}
            </span>
          </p>
          <div class="mt-3 h-32" role="img" :aria-label="chartText">
            <Bar :data="chartData" :options="chartOptions" />
          </div>
        </template>
        <template v-else>
          <p class="text-sm text-muted">
            {{ t('dashboard.noBills') }}
          </p>
          <RouterLink v-if="d?.is_owner && !media?.draft" :to="`${base}/billing`" class="mt-2 inline-block text-sm font-medium text-sage hover:text-forest">
            {{ t('dashboard.createBill') }}
          </RouterLink>
        </template>
      </DashboardTile>

      <!-- Shopping -->
      <DashboardTile
        class="sm:order-2 xl:order-4"
        :title="t('dashboard.shopping')"
        :icon="ShoppingCart"
        :to="`${base}/expenses`"
        :loading="loading"
        :error="null"
      >
        <template v-if="shopping">
          <p v-if="shopping.next_user" class="flex items-center gap-2 text-sm">
            {{ t('dashboard.buys') }}
            <PersonBadge :name="shopping.next_user.display_name" :color="shopping.next_user.color_hex" bold />
          </p>
          <dl class="num mt-2 grid grid-cols-[1fr_auto] gap-x-3 text-sm">
            <dt class="text-muted">
              {{ t('dashboard.spentYear', { year: shopping.billing_year }) }}
            </dt>
            <dd class="text-right font-semibold">
              {{ money(shopping.year_spent, lang) }}
            </dd>
            <dt class="text-muted">
              {{ t('dashboard.spentMonth') }}
            </dt>
            <dd class="text-right">
              {{ money(shopping.month_spent, lang) }}
            </dd>
          </dl>
          <p v-if="compare(shopping.year_spent, '0') === 0" class="mt-2 text-sm text-muted">
            {{ t('dashboard.noPurchases') }}
          </p>
          <template v-if="shopping.ranking.length">
            <p class="mt-4 text-sm text-muted">
              {{ t('dashboard.queue') }}
            </p>
            <ul class="mt-1 flex flex-col gap-1.5 text-sm">
              <li v-for="r in shopping.ranking" :key="r.user_id" class="grid grid-cols-[minmax(0,6rem)_1fr_auto] items-center gap-2" :class="r.user_id === session.me?.id ? 'font-semibold' : ''">
                <PersonBadge :name="r.display_name" :color="r.color_hex" />
                <span class="h-2 rounded-full bg-leaf">
                  <span class="block h-2 rounded-full bg-sage" :style="{ width: bar(r.total) }" />
                </span>
                <span class="num text-right">{{ money(r.total, lang) }}</span>
              </li>
            </ul>
          </template>
        </template>
      </DashboardTile>

      <!-- Maintenance -->
      <DashboardTile
        class="sm:order-5 xl:order-6"
        :title="t('dashboard.maintenance')"
        :icon="Wrench"
        :to="`${base}/maintenance`"
        :loading="loading"
        :error="null"
      >
        <p v-if="!d?.maintenance.length" class="text-sm text-muted">
          {{ t('dashboard.noDue') }}
        </p>
        <ul v-else class="flex flex-col gap-2 text-sm">
          <li v-for="item in d.maintenance" :key="item.id" class="flex items-start justify-between gap-2">
            <span>
              <span class="block font-medium">{{ item.name }}</span>
              <span class="num block text-xs text-muted">{{ dueText(item) }} · {{ day(item.next_due_date) }}</span>
            </span>
            <StatusTag v-if="item.state !== 'OK'" :status="item.state" />
          </li>
        </ul>
      </DashboardTile>

      <!-- Activity: each entry leads to its section -->
      <DashboardTile
        class="sm:order-6 xl:order-5 xl:col-span-2"
        :title="t('dashboard.activity')"
        :icon="History"
        :loading="loading"
        :error="null"
      >
        <p v-if="!d?.activity.length" class="text-sm text-muted">
          {{ t('dashboard.noActivity') }}
        </p>
        <ol v-else class="flex flex-col divide-y divide-line text-sm">
          <li v-for="entry in d.activity" :key="entry.id">
            <RouterLink
              :to="`${base}/${entry.module === 'MAINTENANCE' ? 'maintenance' : 'expenses'}`"
              class="flex flex-wrap items-center gap-x-2 gap-y-0.5 rounded-md py-1.5 hover:bg-canvas"
            >
              <PersonBadge :name="entry.actor_name" :color="entry.actor_color" bold />
              <span class="text-muted">{{ t(`nav.${entry.module === 'MAINTENANCE' ? 'maintenance' : 'expenses'}`) }}</span>
              <span>{{ t(`audit.action.${entry.action}`) }} {{ entry.object_label }}</span>
              <span class="ml-auto text-xs text-muted">{{ ago(entry.created_at, lang) }}</span>
            </RouterLink>
          </li>
        </ol>
      </DashboardTile>
    </div>
  </div>
</template>
