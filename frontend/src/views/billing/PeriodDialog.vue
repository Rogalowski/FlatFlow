<script setup lang="ts">
/** Create a billing period (a month or a sub-period of a move-out) or edit a draft's header. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import { isLocale } from '@/i18n'
import { calendarNames } from '@/i18n/calendar'
import { useFeedback } from '@/lib/feedback'
import { today } from '@/lib/format'
import { useSessionStore } from '@/stores/session'

type Period = Schemas['PeriodOut']

const props = defineProps<{ period?: Period | null }>()
const emit = defineEmits<{ saved: [period: Period] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()

const TYPES = ['FULL_MONTH', 'PARTIAL_SUBPERIOD', 'MOVE_OUT'] as const
/** Nobody moves out of a family's bills (an older period of that type keeps it). */
const types = computed(() =>
  TYPES.filter((value) => value !== 'MOVE_OUT' || !session.isFamily || props.period?.period_type === value).map((value) => ({
    value,
    label: t(`billing.periodType.${value}`),
  })),
)
const thisYear = Number(today().slice(0, 4))
const years = [thisYear - 2, thisYear - 1, thisYear, thisYear + 1].map((y) => ({ value: y, label: String(y) }))
const months = computed(() =>
  calendarNames(isLocale(locale.value) ? locale.value : 'pl').months.map((label, i) => ({ value: i + 1, label })),
)
const form = reactive({
  year: thisYear,
  monthNo: Number(today().slice(5, 7)),
  period_type: 'FULL_MONTH' as (typeof TYPES)[number],
  date_from: '',
  date_to: '',
  reading_date: '',
  include_rent: false,
  label: '',
  notes: '',
  with_entries: true,
})
const busy = ref(false)

watch(visible, (open) => {
  if (!open) return
  const p = props.period
  Object.assign(form, {
    year: p?.year ?? thisYear,
    monthNo: p?.month ?? Number(today().slice(5, 7)),
    period_type: (p?.period_type as (typeof TYPES)[number]) ?? 'FULL_MONTH',
    date_from: p?.date_from ?? '',
    date_to: p?.date_to ?? '',
    reading_date: p?.reading_date ?? '',
    include_rent: p?.include_rent ?? false,
    label: p?.label ?? '',
    notes: p?.notes ?? '',
    with_entries: true,
  })
})

async function save() {
  const id = session.apartmentId!
  // PATCH: a field left empty is not sent (null is only valid for the reading date)
  const fields = {
    period_type: form.period_type,
    reading_date: form.reading_date || null,
    include_rent: form.include_rent,
    notes: form.notes,
    ...(form.date_from ? { date_from: form.date_from } : {}),
    ...(form.date_to ? { date_to: form.date_to } : {}),
    ...(form.label.trim() ? { label: form.label.trim() } : {}),
  }
  busy.value = true
  try {
    const saved = props.period
      ? await call(
          api.PATCH('/api/apartments/{apartment_id}/billing-periods/{period_id}/', {
            params: { path: { apartment_id: id, period_id: props.period.id } },
            body: fields,
          }),
        )
      : await call(
          api.POST('/api/apartments/{apartment_id}/billing-periods/', {
            params: { path: { apartment_id: id } },
            body: { ...fields, year: form.year, month: form.monthNo, with_entries: form.with_entries },
          }),
        )
    visible.value = false
    emit('saved', saved)
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="period ? t('billing.editPeriod') : t('billing.newPeriod')" width="md">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <div v-if="!period" class="grid grid-cols-[1fr_6rem] gap-2">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('billing.month') }}
          <UiSelect v-model="form.monthNo" :options="months" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('expenses.year') }}
          <UiSelect v-model="form.year" :options="years" />
        </label>
      </div>
      <label class="flex flex-col gap-1.5 text-sm font-medium" :class="period ? 'sm:col-span-2' : ''">
        {{ t('billing.type') }}
        <UiSelect v-model="form.period_type" :options="types" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.dateFrom') }}
        <input v-model="form.date_from" type="date" :required="form.period_type !== 'FULL_MONTH'" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.dateTo') }}
        <input v-model="form.date_to" type="date" :required="form.period_type !== 'FULL_MONTH'" class="field">
      </label>
      <p v-if="form.period_type === 'FULL_MONTH'" class="-mt-2 text-xs text-muted sm:col-span-2">
        {{ t('billing.wholeMonthHint') }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.readingDate') }}
        <input v-model="form.reading_date" type="date" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.label') }}
        <input v-model="form.label" maxlength="60" :placeholder="t('billing.labelHint')" class="field">
      </label>
      <label v-if="!session.isFamily" class="flex items-center gap-2 text-sm font-medium sm:col-span-2">
        <input v-model="form.include_rent" type="checkbox" class="check">
        {{ t('billing.includeRent') }}
      </label>
      <label v-if="!period" class="flex items-center gap-2 text-sm font-medium sm:col-span-2">
        <input v-model="form.with_entries" type="checkbox" class="check">
        {{ t('billing.withEntries') }}
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('billing.notes') }}
        <textarea v-model="form.notes" rows="2" class="field" />
      </label>
      <div class="flex justify-end gap-2 sm:col-span-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy">
          {{ t('common.save') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
