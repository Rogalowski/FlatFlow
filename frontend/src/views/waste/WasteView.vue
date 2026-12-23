<script setup lang="ts">
/** The waste calendar (stage 13): what goes out next, then every coming collection by month. The
 *  owner and the managers add dates by a rule or from a calendar file; everybody reads them. */
import { CalendarPlus, ExternalLink, FileUp, Pencil } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import WasteName from '@/components/WasteName.vue'
import { isLocale, type Locale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { addDays, parse } from '@/lib/dates'
import { errorMessage } from '@/lib/feedback'
import { day, longDay, today } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { byMonth, nearKey, type Pickup } from '@/lib/waste'
import { useSessionStore } from '@/stores/session'
import AddPickupsDialog from '@/views/waste/AddPickupsDialog.vue'
import ImportIcsDialog from '@/views/waste/ImportIcsDialog.vue'
import PickupDialog from '@/views/waste/PickupDialog.vue'

const TIMETABLES = 'https://pluginssl.ecoharmonogram.pl/pluginssl/show/'
/** As on the dashboard: this close to the last date it is time for the next timetable. */
const ENDS_SOON = 21

const { t, locale } = useI18n()
const session = useSessionStore()
const lang = computed<Locale>(() => (isLocale(locale.value) ? locale.value : 'pl'))
const names = computed(() => calendarNames(lang.value))

const pickups = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/waste/', { params: { path: { apartment_id: session.apartmentId! } } })),
)
watch(
  () => session.apartmentId,
  () => {
    pickups.data.value = undefined
    void pickups.reload()
  },
  { immediate: true },
)

const months = computed(() => byMonth(pickups.data.value ?? []))
const next = computed(() => months.value[0]?.days[0])
const last = computed(() => pickups.data.value?.at(-1)?.date)
const endsSoon = computed(() => !!last.value && last.value <= addDays(today(), ENDS_SOON))

function near(date: string): string {
  const key = nearKey(date, today())
  return key ? t(key) : ''
}
function monthName(month: string): string {
  return `${names.value.months[Number(month.slice(5)) - 1]} ${month.slice(0, 4)}`
}
function weekday(date: string): string {
  return names.value.weekdaysShort[(parse(date).getDay() + 6) % 7]!
}

const adding = ref(false)
const importing = ref(false)
const changing = ref(false)
const chosen = ref<Pickup | null>(null)
const sameKind = computed(
  () => pickups.data.value?.filter((p) => p.fraction === chosen.value?.fraction && p.label === chosen.value.label).length ?? 0,
)
function change(pickup: Pickup) {
  chosen.value = pickup
  changing.value = true
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('waste.title')" :description="t('pages.waste')" photo="yard">
      <template v-if="session.canManage('WASTE')" #default>
        <UiButton @click="adding = true">
          <CalendarPlus class="size-4" />
          {{ t('waste.add') }}
        </UiButton>
        <UiButton variant="outline" @click="importing = true">
          <FileUp class="size-4" />
          {{ t('waste.import') }}
        </UiButton>
      </template>
    </PageHeader>

    <UiSkeleton v-if="pickups.loading.value && !pickups.data.value" height="10rem" />
    <p v-else-if="pickups.error.value" class="text-sm text-alert">
      {{ errorMessage(pickups.error.value) }}
    </p>
    <div v-else-if="!next" class="card">
      <EmptyState :title="t('waste.empty')" :hint="t(session.canManage('WASTE') ? 'waste.emptyHint' : 'waste.emptyMember')" />
    </div>
    <template v-else>
      <section class="card-fill bg-tile-waste p-5 sm:p-6" aria-labelledby="waste-next">
        <h2 id="waste-next" class="text-sm text-muted">
          {{ t('waste.next') }}
        </h2>
        <p class="mt-1 text-2xl font-extrabold tracking-tight text-balance sm:text-3xl">
          <template v-if="near(next.date)">
            {{ near(next.date) }},
          </template>
          {{ longDay(next.date, lang) }}
        </p>
        <ul class="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-lg">
          <li v-for="p in next.pickups" :key="p.id">
            <WasteName :fraction="p.fraction" :label="p.label" />
          </li>
        </ul>
      </section>

      <UiAlert v-if="endsSoon && session.canManage('WASTE')" severity="warn">
        {{ t('waste.endsSoon', { date: day(last) }) }}
      </UiAlert>

      <div class="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <section v-for="m in months" :key="m.month" class="card p-5" :aria-labelledby="`waste-${m.month}`">
          <h2 :id="`waste-${m.month}`" class="mb-2 font-semibold text-brand first-letter:uppercase">
            {{ monthName(m.month) }}
          </h2>
          <ol class="flex flex-col divide-y divide-line">
            <li v-for="d in m.days" :key="d.date" class="grid grid-cols-[4.5rem_1fr] items-start gap-3 py-1.5">
              <p class="num flex min-h-9 items-center gap-1.5">
                <span class="w-6 text-right text-lg font-bold">{{ Number(d.date.slice(8)) }}</span>
                <span class="text-sm text-muted">{{ weekday(d.date) }}</span>
              </p>
              <ul class="flex flex-col">
                <li v-for="p in d.pickups" :key="p.id">
                  <button
                    v-if="session.canManage('WASTE')"
                    type="button"
                    class="group flex min-h-9 w-full items-center gap-2 rounded-lg px-2 text-left text-sm hover:bg-tint focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none pointer-coarse:min-h-11"
                    @click="change(p)"
                  >
                    <WasteName :fraction="p.fraction" :label="p.label" class="mr-auto" />
                    <Pencil class="size-3.5 shrink-0 text-muted group-hover:text-accent" :aria-label="t('common.edit')" />
                  </button>
                  <WasteName v-else :fraction="p.fraction" :label="p.label" class="min-h-9 px-2 text-sm" />
                </li>
              </ul>
            </li>
          </ol>
        </section>
      </div>
    </template>

    <section v-if="session.canManage('WASTE')" class="card p-5" aria-labelledby="waste-sources">
      <h2 id="waste-sources" class="font-semibold text-brand">
        {{ t('waste.sources.title') }}
      </h2>
      <p class="mt-1 max-w-prose text-sm text-muted">
        {{ t('waste.sources.text') }}
      </p>
      <a :href="TIMETABLES" target="_blank" rel="noopener noreferrer" class="mt-3 inline-flex items-center gap-1.5 text-sm font-medium text-accent hover:text-brand hover:underline">
        <ExternalLink class="size-4" aria-hidden="true" />
        {{ t('waste.sources.link') }}
      </a>
    </section>

    <template v-if="session.canManage('WASTE')">
      <AddPickupsDialog v-model:visible="adding" @saved="pickups.reload" />
      <ImportIcsDialog v-model:visible="importing" @saved="pickups.reload" />
      <PickupDialog v-model:visible="changing" :pickup="chosen" :same-kind="sameKind" @saved="pickups.reload" />
    </template>
  </section>
</template>
