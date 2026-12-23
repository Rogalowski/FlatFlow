<script setup lang="ts">
/**
 * Usage statistics for the system's superuser (H11 of stage 10): active people, screens and
 * actions, activity per day and the people with their last activity. Names come as route names
 * and i18n keys and are shown as the labels the people saw.
 */
import { BarElement, CategoryScale, Chart as ChartJS, LinearScale, Tooltip, type ChartData, type ChartOptions } from 'chart.js'
import { Activity, MousePointerClick, MonitorSmartphone, Users } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { Bar } from 'vue-chartjs'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call } from '@/api/client'
import PageHeader from '@/components/PageHeader.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { isLocale } from '@/i18n'
import { chartColors, chartKey } from '@/lib/chart'
import { errorMessage } from '@/lib/feedback'
import { ago, day } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'

ChartJS.register(BarElement, CategoryScale, LinearScale, Tooltip)

const { t, locale, getLocaleMessage } = useI18n()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const router = useRouter()
const days = ref('30')
const ranges = computed(() => [7, 30, 90].map((value) => ({ value: String(value), label: t('usage.lastDays', value) })))
const stats = useLoad(() => call(api.GET('/api/usage/stats/', { params: { query: { days: Number(days.value) } } })))
watch(days, stats.reload, { immediate: true })

const data = computed(() => stats.data.value)
const kpis = computed(() => {
  const s = data.value
  if (!s) return []
  return [
    { icon: Users, label: t('usage.activeToday'), value: s.active_1, hint: t('usage.ofAccounts', { n: s.users_total }) },
    { icon: Activity, label: t('usage.activeWeek'), value: s.active_7, hint: t('usage.activeMonth', { n: s.active_30 }) },
    { icon: MonitorSmartphone, label: t('usage.views'), value: s.views, hint: t('usage.lastDays', s.days) },
    { icon: MousePointerClick, label: t('usage.clicks'), value: s.clicks, hint: t('usage.lastDays', s.days) },
  ]
})

/** A route name or an i18n key as the label people saw. */
function label(name: string): string {
  if (name.startsWith('link:')) return t('usage.link', { name: label(name.slice(5)) })
  const route = router.getRoutes().find((r) => r.name === name)
  if (route?.meta.title) return t(route.meta.title)
  for (const key of [name, `nav.${name}`]) {
    if (typeof messageOf(key) === 'string') return t(key)
  }
  return name
}

/** The message under a dotted key in the current language (a string, a section or nothing). */
function messageOf(key: string): unknown {
  return key.split('.').reduce<unknown>((node, part) => (node && typeof node === 'object' ? (node as Record<string, unknown>)[part] : undefined), getLocaleMessage(locale.value))
}

// Chart.js needs numbers: counts, nothing else
const chartData = computed<ChartData<'bar'>>(() => ({
  labels: (data.value?.per_day ?? []).map((d) => day(d.day).slice(0, 5)),
  datasets: [{ data: (data.value?.per_day ?? []).map((d) => d.events), backgroundColor: chartColors.value.strong, borderRadius: 4 }],
}))
const chartOptions: ChartOptions<'bar'> = {
  responsive: true,
  maintainAspectRatio: false,
  plugins: { legend: { display: false } },
  scales: { x: { grid: { display: false } }, y: { beginAtZero: true, ticks: { precision: 0 } } },
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('usage.title')" :description="t('usage.intro')" photo="desk">
      <UiSegmented v-model="days" :options="ranges" :label="t('usage.title')" />
    </PageHeader>

    <UiSkeleton v-if="stats.loading.value && !data" height="16rem" />
    <p v-else-if="stats.error.value" class="text-sm text-alert">
      {{ errorMessage(stats.error.value) }}
    </p>

    <template v-else-if="data">
      <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <div v-for="k in kpis" :key="k.label" class="card flex items-start gap-3 p-4">
          <span class="rounded-lg bg-tint p-2 text-accent"><component :is="k.icon" class="size-5" /></span>
          <div>
            <p class="text-xs font-medium text-muted">
              {{ k.label }}
            </p>
            <p class="num text-2xl font-semibold text-ink">
              {{ k.value }}
            </p>
            <p class="text-xs text-muted">
              {{ k.hint }}
            </p>
          </div>
        </div>
      </div>

      <section class="card p-5">
        <h2 class="mb-3 text-sm font-semibold text-brand">
          {{ t('usage.perDay') }}
        </h2>
        <p v-if="!data.per_day.length" class="text-sm text-muted">
          {{ t('usage.empty') }}
        </p>
        <div v-else class="h-48" role="img" :aria-label="t('usage.perDay')">
          <Bar :key="chartKey" :data="chartData" :options="chartOptions" />
        </div>
      </section>

      <div class="grid gap-4 lg:grid-cols-2">
        <section v-for="list in [{ title: t('usage.pages'), rows: data.pages }, { title: t('usage.actions'), rows: data.actions }]" :key="list.title" class="card p-5">
          <h2 class="mb-2 text-sm font-semibold text-brand">
            {{ list.title }}
          </h2>
          <p v-if="!list.rows.length" class="text-sm text-muted">
            {{ t('usage.empty') }}
          </p>
          <ol v-else class="divide-y divide-line text-sm">
            <li v-for="row in list.rows" :key="row.name" class="flex items-center gap-3 py-1.5">
              <span class="min-w-0 flex-1 truncate" :title="row.name">{{ label(row.name) }}</span>
              <span class="num font-medium">{{ row.count }}</span>
            </li>
          </ol>
        </section>
      </div>

      <section class="card overflow-x-auto p-5">
        <h2 class="mb-2 text-sm font-semibold text-brand">
          {{ t('usage.people') }}
        </h2>
        <p v-if="!data.people.length" class="text-sm text-muted">
          {{ t('usage.empty') }}
        </p>
        <table v-else class="w-full text-left text-sm">
          <thead class="text-xs text-muted">
            <tr>
              <th class="py-1.5 pr-3 font-medium">
                {{ t('usage.person') }}
              </th>
              <th class="py-1.5 pr-3 text-right font-medium">
                {{ t('usage.views') }}
              </th>
              <th class="py-1.5 pr-3 text-right font-medium">
                {{ t('usage.clicks') }}
              </th>
              <th class="py-1.5 pr-3 font-medium">
                {{ t('usage.topPage') }}
              </th>
              <th class="py-1.5 font-medium">
                {{ t('usage.lastSeen') }}
              </th>
            </tr>
          </thead>
          <tbody class="divide-y divide-line">
            <tr v-for="p in data.people" :key="p.id">
              <td class="py-1.5 pr-3">
                <span class="font-medium">{{ p.display_name }}</span>
                <span v-if="p.email" class="block text-xs text-muted">{{ p.email }}</span>
              </td>
              <td class="py-1.5 pr-3 text-right">
                {{ p.views }}
              </td>
              <td class="py-1.5 pr-3 text-right">
                {{ p.clicks }}
              </td>
              <td class="py-1.5 pr-3">
                {{ p.top_page ? label(p.top_page) : '–' }}
              </td>
              <td class="py-1.5 text-muted">
                {{ ago(p.last_seen, lang) }}
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </template>
  </section>
</template>
