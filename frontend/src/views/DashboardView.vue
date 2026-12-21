<script setup lang="ts">
import { CalendarDays, ShoppingCart, Wrench, Zap } from '@lucide/vue'
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import ApartmentCover from '@/components/ApartmentCover.vue'
import DashboardTile from '@/components/DashboardTile.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { isLocale } from '@/i18n'
import { addDays, mondayOf } from '@/lib/dates'
import { day, money, today } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

const { t, locale } = useI18n()
const session = useSessionStore()
const apartment = useApartmentStore()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const path = computed(() => ({ path: { apartment_id: session.apartmentId! } }))
const base = computed(() => `/apartments/${session.apartmentId}`)

const media = useLoad(async () => {
  const periods = await call(api.GET('/api/apartments/{apartment_id}/billing-periods/', { params: path.value }))
  const latest = periods.findLast((p) => p.status !== 'DRAFT') ?? (session.isOwner ? periods.at(-1) : undefined)
  if (!latest) return null
  return call(
    api.GET('/api/apartments/{apartment_id}/billing-periods/{period_id}/', {
      params: { path: { apartment_id: session.apartmentId!, period_id: latest.id } },
    }),
  )
})
const shopping = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/expenses/summary/', { params: path.value })),
)
const monday = mondayOf(today())
const cleaning = useLoad(() =>
  call(
    api.GET('/api/apartments/{apartment_id}/cleaning-slots/', {
      params: { ...path.value, query: { date_from: monday, date_to: addDays(monday, 13) } },
    }),
  ),
)
const service = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/maintenance/', { params: path.value })),
)

watch(
  [() => session.apartmentId, () => session.profileVersion],
  () => Promise.all([media.reload(), shopping.reload(), cleaning.reload(), service.reload()]),
  { immediate: true },
)

// A participant sees only his own share of the period; the owner sees how many are paid
const myShare = computed(() => (session.isOwner ? null : (media.data.value?.shares[0] ?? null)))
const paidShares = computed(() => media.data.value?.shares.filter((s) => s.payment_status === 'PAID').length ?? 0)
const nextBuyer = computed(() => shopping.data.value?.residents.find((r) => r.is_next) ?? null)
const myBalance = computed(() => shopping.data.value?.residents.find((r) => r.user_id === session.me?.id) ?? null)
const weeks = computed(() => cleaning.data.value ?? [])
const alerts = computed(() => (service.data.value ?? []).filter((i) => i.state === 'DUE_SOON' || i.state === 'OVERDUE'))

function isMine(users: { id: number }[]): boolean {
  return users.some((u) => u.id === session.me?.id)
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <ApartmentCover v-if="apartment.current" :apartment="apartment.current" />
    <UiSkeleton v-else height="11rem" />

    <div class="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <DashboardTile :title="t('dashboard.media')" :icon="Zap" :to="`${base}/billing`" :loading="media.loading.value" :error="media.error.value">
        <template v-if="media.data.value">
          <div class="flex items-center justify-between gap-2">
            <span class="font-medium">{{ media.data.value.label }}</span>
            <StatusTag :status="media.data.value.status" />
          </div>
          <template v-if="myShare">
            <p class="num mt-3 text-2xl font-semibold">
              {{ money(myShare.remaining_amount, lang) }}
            </p>
            <p class="text-sm text-muted">
              {{ t('dashboard.leftToPay') }} · {{ t('dashboard.due', { date: day(myShare.due_date) }) }}
            </p>
            <StatusTag class="mt-2" :status="myShare.payment_status" />
          </template>
          <template v-else>
            <p class="num mt-3 text-2xl font-semibold">
              {{ money(media.data.value.total_gross, lang) }}
            </p>
            <p class="text-sm text-muted">
              {{ t('dashboard.paidShares', { paid: paidShares, all: media.data.value.shares.length }) }}
            </p>
          </template>
        </template>
        <p v-else class="text-sm text-muted">
          {{ t('dashboard.noBills') }}
        </p>
      </DashboardTile>

      <DashboardTile :title="t('dashboard.shopping')" :icon="ShoppingCart" :to="`${base}/expenses`" :loading="shopping.loading.value" :error="shopping.error.value">
        <template v-if="shopping.data.value">
          <p class="text-sm text-muted">
            {{ t('dashboard.nextBuyer') }}
          </p>
          <p class="mt-1 text-xl font-semibold text-forest">
            <PersonBadge v-if="nextBuyer" :name="nextBuyer.display_name" :color="nextBuyer.color_hex" bold />
            <template v-else>
              {{ t('common.none') }}
            </template>
          </p>
          <p v-if="myBalance" class="num mt-3 text-sm">
            {{ t('dashboard.yourTotal', { year: shopping.data.value.billing_year }) }}
            <span class="font-semibold">{{ money(myBalance.total, lang) }}</span>
          </p>
        </template>
      </DashboardTile>

      <DashboardTile :title="t('dashboard.cleaning')" :icon="CalendarDays" :to="`${base}/cleaning`" :loading="cleaning.loading.value" :error="cleaning.error.value">
        <p v-if="!weeks.length" class="text-sm text-muted">
          {{ t('dashboard.noCleaning') }}
        </p>
        <ul v-else class="flex flex-col gap-3">
          <li v-for="week in weeks" :key="week.id">
            <p class="text-xs font-semibold tracking-wide text-muted uppercase">
              {{ week.week_start === monday ? t('dashboard.thisWeek') : t('dashboard.nextWeek') }}
            </p>
            <p v-if="week.is_skipped" class="text-sm text-muted">
              {{ t('dashboard.nobody') }}
            </p>
            <p
              v-for="duty in week.assignments"
              :key="duty.id"
              class="flex flex-wrap items-center gap-x-1.5 text-sm"
              :class="isMine(duty.users) ? 'font-semibold text-forest' : ''"
            >
              <span>
                {{ duty.duty_name }}<template v-if="duty.assigned_date">
                  ({{ day(duty.assigned_date) }})
                </template>:
              </span>
              <span
                v-for="(u, idx) in duty.users"
                :key="u.id"
                class="inline-flex items-center gap-1"
              >
                <span
                  class="size-2 shrink-0 rounded-full ring-1 ring-black/10"
                  aria-hidden="true"
                  :style="{ backgroundColor: u.color_hex }"
                />
                <span>{{ u.display_name }}<template v-if="idx < duty.users.length - 1">,</template></span>
              </span>
            </p>
          </li>
        </ul>
      </DashboardTile>

      <DashboardTile :title="t('dashboard.maintenance')" :icon="Wrench" :to="`${base}/maintenance`" :loading="service.loading.value" :error="service.error.value">
        <p v-if="!alerts.length" class="text-sm text-muted">
          {{ t('dashboard.allOnTime') }}
        </p>
        <ul v-else class="flex flex-col gap-2">
          <li v-for="item in alerts" :key="item.id" class="flex items-center justify-between gap-2 text-sm">
            <span>{{ item.name }}</span>
            <StatusTag :status="item.state" />
          </li>
        </ul>
      </DashboardTile>
    </div>
  </div>
</template>
