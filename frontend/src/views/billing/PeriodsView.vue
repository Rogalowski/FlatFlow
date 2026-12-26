<script setup lang="ts">
import { Plus } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call, type Schemas } from '@/api/client'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { day, money } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'
import PeriodDialog from '@/views/billing/PeriodDialog.vue'

const { t, locale } = useI18n()
const router = useRouter()
const session = useSessionStore()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const creating = ref(false)

const periods = useLoad(() =>
  call(
    api.GET('/api/apartments/{apartment_id}/billing-periods/', {
      params: { path: { apartment_id: session.apartmentId! } },
    }),
  ),
)
watch(() => session.apartmentId, periods.reload, { immediate: true })

/** Newest first, grouped by year. */
const years = computed(() => {
  const groups = new Map<number, Schemas['PeriodSummaryOut'][]>()
  for (const period of [...(periods.data.value ?? [])].reverse()) {
    groups.set(period.year, [...(groups.get(period.year) ?? []), period])
  }
  return [...groups.entries()]
})

function open(id: number) {
  void router.push({ name: 'period', params: { apartmentId: session.apartmentId, periodId: id } })
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('billing.periods')" :description="t(session.isFamily ? 'pages.family.billing' : 'pages.billing')" photo="lamp">
      <template v-if="session.canManage('BILLING')" #default>
        <UiButton @click="creating = true">
          <Plus class="size-4" />
          {{ t('billing.newPeriod') }}
        </UiButton>
      </template>
    </PageHeader>

    <div v-if="periods.loading.value && !periods.data.value" class="flex flex-col gap-2">
      <UiSkeleton v-for="i in 3" :key="i" height="4rem" />
    </div>
    <p v-else-if="periods.error.value" class="text-sm text-alert">
      {{ errorMessage(periods.error.value) }}
    </p>
    <div v-else-if="!years.length" class="card">
      <EmptyState :title="session.canManage('BILLING') ? t('billing.noPeriodsOwner') : t('billing.noPeriods')" />
    </div>

    <div v-for="[year, items] in years" :key="year" class="flex flex-col gap-2">
      <h2 class="text-sm font-semibold text-muted">
        {{ year }}
      </h2>
      <ul class="card divide-y divide-line">
        <li v-for="period in items" :key="period.id">
          <button
            type="button"
            class="flex w-full cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-left hover:bg-canvas"
            @click="open(period.id)"
          >
            <span class="min-w-24 font-medium">{{ period.label }}</span>
            <span class="text-sm text-muted">
              {{ day(period.date_from) }} – {{ day(period.date_to) }}
              <template v-if="period.period_type !== 'FULL_MONTH'">· {{ t(`billing.periodType.${period.period_type}`) }}</template>
            </span>
            <span class="ml-auto flex items-center gap-3">
              <span class="num font-semibold">{{ money(period.total_gross, lang) }}</span>
              <StatusTag :status="period.status" />
            </span>
          </button>
        </li>
      </ul>
    </div>

    <PeriodDialog v-model:visible="creating" @saved="(p) => open(p.id)" />
  </section>
</template>
