<script setup lang="ts">
/** A resident books a cleaning duty for himself: a day of the week or the whole week (H6 of
 *  stage 10). The booking is in the calendar at once; the others are notified. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import { isLocale } from '@/i18n'
import { weekdaysFrom } from '@/i18n/calendar'
import { useFeedback } from '@/lib/feedback'
import { day } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import { weekDays, type Duty } from '@/views/cleaning/cleaning'

const props = defineProps<{ start: string; date: string | null; duties: Duty[] }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({ duty_type_id: null as number | null, assigned_date: null as string | null, note: '' })

const dutyOptions = computed(() => props.duties.filter((d) => d.is_active).map((d) => ({ value: d.id, label: d.name })))
const dayOptions = computed(() => {
  const names = weekdaysFrom(isLocale(locale.value) ? locale.value : 'pl', session.weekStartsOn)
  return [
    { value: null, label: t('cleaning.wholeWeek') },
    ...weekDays(props.start).map((date, i) => ({ value: date, label: `${names[i]} ${day(date)}` })),
  ]
})

watch(visible, (open) => {
  if (open) Object.assign(form, { duty_type_id: dutyOptions.value[0]?.value ?? null, assigned_date: props.date, note: '' })
})

async function save() {
  busy.value = true
  try {
    await call(
      api.POST('/api/apartments/{apartment_id}/cleaning-bookings/', {
        params: { path: { apartment_id: session.apartmentId! } },
        body: { week_start: props.start, duty_type_id: form.duty_type_id!, assigned_date: form.assigned_date, note: form.note.trim() },
      }),
    )
    visible.value = false
    feedback.done(t('cleaning.booked'))
    emit('saved')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('cleaning.book')" width="sm">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <p class="text-sm text-muted">
        {{ t('cleaning.bookHint') }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.duty') }}
        <UiSelect v-model="form.duty_type_id" :options="dutyOptions" required />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.when') }}
        <UiSelect v-model="form.assigned_date" :options="dayOptions" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.note') }}
        <input v-model="form.note" maxlength="200" class="field">
      </label>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!form.duty_type_id">
          {{ t('cleaning.book') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
