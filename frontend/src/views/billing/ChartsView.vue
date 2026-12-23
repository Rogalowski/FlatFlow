<script setup lang="ts">
/** Cost and physical usage (m3, kWh) of each utility, month by month, one line per year. */
import {
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type ChartData,
  type ChartOptions,
} from 'chart.js'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { computed, ref, watch } from 'vue'
import { Line } from 'vue-chartjs'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import { isLocale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { chartColors, chartKey, POINTS } from '@/lib/chart'
import { errorMessage } from '@/lib/feedback'
import { unitLabel } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

ChartJS.register(CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend)

const { t, locale } = useI18n()
const session = useSessionStore()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const metric = ref<'cost' | 'usage'>('cost')
const serviceId = ref<number | null>(null)

const series = useLoad(() =>
  call(
    api.GET('/api/apartments/{apartment_id}/analytics/utilities/', {
      params: { path: { apartment_id: session.apartmentId! } },
    }),
  ),
)
watch(() => session.apartmentId, series.reload, { immediate: true })
watch(series.data, (data) => {
  if (data && !data.some((s) => s.utility_service_id === serviceId.value)) {
    serviceId.value = data[0]?.utility_service_id ?? null
  }
})

const metrics = computed(() => [
  { value: 'cost', label: t('charts.cost') },
  { value: 'usage', label: t('charts.usage') },
])
const selected = computed(() => series.data.value?.find((s) => s.utility_service_id === serviceId.value) ?? null)
const unit = computed(() => (metric.value === 'cost' ? t('charts.currency') : unitLabel(selected.value?.unit ?? '')))

// Chart.js needs numbers: the amounts become floats here only to be drawn (design F4)
const data = computed<ChartData<'line'>>(() => {
  const points = selected.value?.points ?? []
  const years = [...new Set(points.map((p) => p.year))].sort()
  return {
    labels: calendarNames(lang.value).monthsShort,
    datasets: years.map((year, i) => {
      const color = chartColors.value.years[i % chartColors.value.years.length]
      const values: (number | null)[] = Array.from({ length: 12 }, () => null)
      for (const p of points.filter((x) => x.year === year)) values[p.month - 1] = Number(p[metric.value])
      return { label: String(year), data: values, borderColor: color, backgroundColor: color, pointStyle: POINTS[i % POINTS.length], pointRadius: 4, tension: 0.3, spanGaps: true }
    }),
  }
})

const options = computed<ChartOptions<'line'>>(() => {
  const number = new Intl.NumberFormat(lang.value === 'pl' ? 'pl-PL' : 'en-GB', { maximumFractionDigits: 2 })
  return {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: 'index', intersect: false },
    plugins: {
      legend: { position: 'bottom', labels: { usePointStyle: true } },
      tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${number.format(c.parsed.y ?? 0)} ${unit.value}` } },
    },
    scales: { y: { beginAtZero: true, title: { display: true, text: unit.value } } },
  }
})
</script>

<template>
  <section class="card flex flex-col gap-4 p-5">
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-lg font-semibold text-brand">
        {{ t('charts.title') }}
      </h1>
      <UiSelect v-if="series.data.value?.length" v-model="serviceId" class="w-auto" :options="series.data.value.map((o) => ({ value: o.utility_service_id, label: o.name }))" :aria-label="t('billing.utility')" />
      <UiSegmented v-model="metric" :options="metrics" :label="t('charts.title')" />
    </div>
    <UiSkeleton v-if="series.loading.value && !series.data.value" height="18rem" />
    <p v-else-if="series.error.value" class="text-sm text-alert">
      {{ errorMessage(series.error.value) }}
    </p>
    <p v-else-if="!series.data.value?.length" class="py-10 text-center text-sm text-muted">
      {{ t('charts.empty') }}
    </p>
    <div v-else class="h-72 sm:h-96">
      <Line :key="chartKey" :data="data" :options="options" />
    </div>
  </section>
</template>
