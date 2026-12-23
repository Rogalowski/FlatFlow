<script setup lang="ts">
/** Collections from a calendar file (`.ics`): read in the browser, each name of an event matched
 *  to the kinds of waste (guessed, then corrected by the person), then only the dates are sent. */
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import WasteName from '@/components/WasteName.vue'
import { useFeedback } from '@/lib/feedback'
import { day, today } from '@/lib/format'
import { readIcs, type IcsGroup } from '@/lib/ics'
import { addPickups, FRACTION_LIST, guess, lastDay, type Fraction, type NewPickup } from '@/lib/waste'
import { useSessionStore } from '@/stores/session'

const MAX_BYTES = 2 * 1024 * 1024

const visible = defineModel<boolean>('visible', { required: true })
const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const problem = ref('')
const groups = ref<(IcsGroup & { fractions: Fraction[] })[]>([])

watch(visible, () => {
  problem.value = ''
  groups.value = []
})

async function read(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  problem.value = ''
  groups.value = []
  if (!file) return
  if (file.size > MAX_BYTES) {
    problem.value = t('waste.ics.tooBig')
    return
  }
  try {
    const now = today()
    groups.value = (await readIcs(await file.text(), now, lastDay(now))).map((g) => ({ ...g, fractions: guess(g.name) }))
    if (!groups.value.length) problem.value = t('waste.ics.nothing')
  } catch {
    problem.value = t('waste.ics.unreadable')
  }
}

const pickups = computed<NewPickup[]>(() => {
  const found = new Map<string, NewPickup>()
  for (const group of groups.value) {
    for (const fraction of group.fractions) {
      const label = fraction === 'OTHER' ? group.name.slice(0, 80).trim() : ''
      for (const date of group.dates) found.set(`${date} ${fraction} ${label}`, { fraction, label, date })
    }
  }
  return [...found.values()]
})

async function save() {
  let added = 0
  let skipped = 0
  busy.value = true
  try {
    await addPickups(session.apartmentId!, pickups.value, (a, s) => {
      added += a
      skipped += s
    })
    feedback.done(skipped ? t('waste.addedSome', { added, skipped }) : t('waste.added', { n: added }))
    visible.value = false
  } catch (error) {
    feedback.fail(error)
    if (added) feedback.done(t('waste.added', { n: added })) // the batches before the failed one
  } finally {
    busy.value = false
    if (added) emit('saved')
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('waste.ics.title')" width="lg">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('waste.ics.file') }}
        <input type="file" accept=".ics,text/calendar" class="field" @change="read">
        <span class="font-normal text-muted">{{ t('waste.ics.hint') }}</span>
      </label>
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>

      <template v-if="groups.length">
        <p class="text-sm">
          {{ t('waste.ics.match') }}
        </p>
        <fieldset v-for="group in groups" :key="group.name" class="border-t border-line pt-3">
          <legend class="float-left mb-2 w-full">
            <span class="block font-semibold break-words">{{ group.name }}</span>
            <span class="num block text-sm text-muted">
              {{ t('waste.ics.range', { from: day(group.dates[0]), to: day(group.dates.at(-1)) }, group.dates.length) }}
            </span>
          </legend>
          <div class="clear-both flex flex-wrap gap-2">
            <label
              v-for="fraction in FRACTION_LIST"
              :key="fraction"
              class="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 text-sm sm:min-h-9"
              :class="group.fractions.includes(fraction) ? 'border-accent bg-tint text-brand' : 'border-line text-muted'"
            >
              <input v-model="group.fractions" type="checkbox" class="check" :value="fraction">
              <WasteName :fraction="fraction" />
            </label>
          </div>
          <p v-if="!group.fractions.length" class="mt-2 text-sm text-muted">
            {{ t('waste.ics.skipped') }}
          </p>
        </fieldset>
      </template>

      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!pickups.length">
          {{ t('waste.save', { n: pickups.length }) }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
