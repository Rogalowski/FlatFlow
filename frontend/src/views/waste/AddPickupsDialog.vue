<script setup lang="ts">
/** New collections of one kind: the first day, how often and until when. The dates are shown
 *  before saving: one moved by a holiday is removed there and its new day added. */
import { Plus, X } from '@lucide/vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { isLocale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { parse } from '@/lib/dates'
import { useFeedback } from '@/lib/feedback'
import { day, today } from '@/lib/format'
import { addPickups, BATCH, FRACTION_LIST, lastDay, repeat, type Fraction } from '@/lib/waste'
import { useSessionStore } from '@/stores/session'

const visible = defineModel<boolean>('visible', { required: true })
const emit = defineEmits<{ saved: [] }>()

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({ fraction: 'MIXED' as Fraction, label: '', first: '', weeks: 2, until: '' })
const removed = ref<string[]>([])
const added = ref<string[]>([])
const single = ref('')

watch(visible, (open) => {
  if (!open) return
  Object.assign(form, { label: '', first: '', weeks: 2, until: '' })
  removed.value = []
  added.value = []
  single.value = ''
})
// A municipality publishes a timetable for a year
watch(
  () => form.first,
  (first) => {
    if (first && form.until < first) form.until = `${first.slice(0, 4)}-12-31`
  },
)
watch([() => form.first, () => form.weeks, () => form.until], () => (removed.value = []))

const fractions = computed(() => FRACTION_LIST.map((value) => ({ value, label: t(`waste.fraction.${value}`) })))
const every = computed(() => [0, 1, 2, 3, 4, 6, 8].map((n) => ({ value: n, label: n ? t('waste.everyWeeks', n) : t('waste.once') })))
const weekdays = computed(() => calendarNames(isLocale(locale.value) ? locale.value : 'pl').weekdaysShort)

const dates = computed(() => {
  const rule = repeat(form.first, form.weeks, form.until).filter((d) => !removed.value.includes(d))
  return [...new Set([...rule, ...added.value])].sort()
})
const tooMany = computed(() => dates.value.length > BATCH)

function remove(date: string) {
  added.value = added.value.filter((d) => d !== date)
  removed.value.push(date)
}

function addSingle() {
  if (!single.value) return
  removed.value = removed.value.filter((d) => d !== single.value)
  added.value.push(single.value)
  single.value = ''
}

async function save() {
  const label = form.fraction === 'OTHER' ? form.label.trim() : ''
  busy.value = true
  try {
    await addPickups(
      session.apartmentId!,
      dates.value.map((date) => ({ fraction: form.fraction, label, date })),
      (n, skipped) => feedback.done(skipped ? t('waste.addedSome', { added: n, skipped }) : t('waste.added', { n })),
    )
    visible.value = false
    emit('saved')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('waste.add')" width="md">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <label class="flex flex-col gap-1.5 text-sm font-medium" :class="form.fraction === 'OTHER' ? '' : 'sm:col-span-2'">
        {{ t('waste.kind') }}
        <UiSelect v-model="form.fraction" :options="fractions" required />
      </label>
      <label v-if="form.fraction === 'OTHER'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('waste.name') }}
        <input v-model="form.label" required maxlength="80" class="field" :placeholder="t('waste.nameExample')">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('waste.first') }}
        <input v-model="form.first" type="date" :required="!added.length" :min="today()" :max="lastDay(today())" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('waste.repeat') }}
        <UiSelect v-model="form.weeks" :options="every" required />
      </label>
      <label v-if="form.weeks" class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('waste.until') }}
        <input v-model="form.until" type="date" :required="!!form.first" :min="form.first || today()" :max="lastDay(today())" class="field">
      </label>

      <fieldset class="flex flex-col gap-2 sm:col-span-2">
        <legend class="mb-2 text-sm font-medium">
          {{ t('waste.dates', { n: dates.length }) }}
        </legend>
        <p class="text-sm text-muted">
          {{ dates.length ? t('waste.datesHint') : t('waste.datesEmpty') }}
        </p>
        <ul v-if="dates.length && !tooMany" class="flex max-h-56 flex-wrap gap-1.5 overflow-y-auto">
          <li v-for="date in dates" :key="date">
            <button
              type="button"
              class="num inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-line px-2.5 text-sm hover:border-alert hover:text-alert"
              :aria-label="t('waste.removeDate', { date: day(date) })"
              @click="remove(date)"
            >
              <span class="text-muted">{{ weekdays[(parse(date).getDay() + 6) % 7] }}</span>
              {{ day(date) }}
              <X class="size-3.5" aria-hidden="true" />
            </button>
          </li>
        </ul>
        <p v-if="tooMany" class="text-sm text-alert" role="alert">
          {{ t('waste.tooManyDates', { max: BATCH }) }}
        </p>
        <div class="flex items-end gap-2">
          <label class="flex flex-1 flex-col gap-1.5 text-sm font-medium">
            {{ t('waste.anotherDate') }}
            <input v-model="single" type="date" :min="today()" :max="lastDay(today())" class="field">
          </label>
          <UiButton variant="outline" :disabled="!single" @click="addSingle">
            <Plus class="size-4" />
            {{ t('waste.addDate') }}
          </UiButton>
        </div>
      </fieldset>

      <div class="flex justify-end gap-2 sm:col-span-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!dates.length || tooMany">
          {{ t('waste.save', { n: dates.length }) }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
