<script setup lang="ts">
/**
 * The month or year report as a PDF (R13 of stage 8): what the user sees in the app. The link
 * goes straight to the API (the session cookie comes along), like the bill PDF. `?year=&month=`
 * from the address (the link in a bill notification) fills the form.
 */
import { FileDown } from '@lucide/vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import PageHeader from '@/components/PageHeader.vue'
import { isLocale, type Locale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { addMonths } from '@/lib/dates'
import { today } from '@/lib/format'
import { useSessionStore } from '@/stores/session'

type Range = 'month' | 'year'
type Scope = 'all' | 'utilities' | 'expenses'

const { t, locale } = useI18n()
const route = useRoute()
const session = useSessionStore()
const lang = computed<Locale>(() => (isLocale(locale.value) ? locale.value : 'pl'))

/** The previous month by default (in January: December of the year before). */
const previous = addMonths(today(), -1)
const thisYear = Number(today().slice(0, 4))
const asked = (name: string, low: number, high: number): number | null => {
  const value = Number(route.query[name])
  return Number.isInteger(value) && value >= low && value <= high ? value : null
}
const form = reactive({
  range: 'month' as Range,
  year: asked('year', 2000, 2100) ?? Number(previous.slice(0, 4)),
  month: asked('month', 1, 12) ?? Number(previous.slice(5, 7)),
  scope: 'all' as Scope,
  lang: lang.value,
})
// Another notification link while the page is open
watch(
  () => route.query,
  () => {
    form.year = asked('year', 2000, 2100) ?? form.year
    form.month = asked('month', 1, 12) ?? form.month
  },
)

const ranges = computed(() => [
  { value: 'month' as Range, label: t('reports.month') },
  { value: 'year' as Range, label: t('reports.year') },
])
/** With one of the two modules there is nothing to choose. */
const scopes = computed(() => {
  const both: Scope[] = session.uses('BILLING') && session.uses('EXPENSES') ? ['all', 'utilities', 'expenses'] : []
  return both.map((value) => ({ value, label: t(`reports.scopes.${value}`) }))
})
const scope = computed<Scope>(() => (scopes.value.length ? form.scope : session.uses('BILLING') ? 'utilities' : 'expenses'))
const languages = computed(() => (['pl', 'en'] as Locale[]).map((value) => ({ value, label: t(`language.name.${value}`) })))
const years = computed(() => {
  // The current year and the 4 before it, and the one from the address if it is older
  const recent = Array.from({ length: 5 }, (_, i) => thisYear - i)
  const all = recent.includes(form.year) ? recent : [...recent, form.year].sort((a, b) => b - a)
  return all.map((value) => ({ value, label: String(value) }))
})
const months = computed(() => calendarNames(lang.value).months.map((name, i) => ({ value: i + 1, label: name })))

const url = computed(() => {
  const query = new URLSearchParams({ year: String(form.year), scope: scope.value, lang: form.lang })
  if (form.range === 'month') query.set('month', String(form.month))
  return `/api/apartments/${session.apartmentId}/reports/pdf/?${query}`
})
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('reports.title')" :description="t('reports.intro')" photo="desk" />
    <div class="card flex max-w-xl flex-col items-start gap-4 p-5">
      <div class="flex flex-col items-start gap-1.5 text-sm font-medium">
        {{ t('reports.range') }}
        <UiSegmented v-model="form.range" :options="ranges" :label="t('reports.range')" />
      </div>
      <div class="grid w-full gap-4 sm:grid-cols-2">
        <label v-if="form.range === 'month'" class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('reports.month') }}
          <UiSelect v-model="form.month" :options="months" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('reports.year') }}
          <UiSelect v-model="form.year" :options="years" />
        </label>
      </div>
      <div v-if="scopes.length" class="flex flex-col items-start gap-1.5 text-sm font-medium">
        {{ t('reports.scope') }}
        <UiSegmented v-model="form.scope" :options="scopes" :label="t('reports.scope')" />
      </div>
      <div class="flex flex-col items-start gap-1.5 text-sm font-medium">
        {{ t('reports.language') }}
        <UiSegmented v-model="form.lang" :options="languages" :label="t('reports.language')" />
      </div>
      <div>
        <a
          :href="url"
          class="inline-flex items-center gap-1.5 rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-fill transition-colors hover:bg-accent focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1 focus-visible:ring-offset-surface focus-visible:outline-none"
        >
          <FileDown class="size-4" aria-hidden="true" />
          {{ t('reports.download') }}
        </a>
      </div>
    </div>
  </section>
</template>
