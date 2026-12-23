<script setup lang="ts">
/** Owner: fill weeks with a duty in turn among the residents (weeks marked "nobody" keep no turn). */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiCheckList from '@/components/ui/UiCheckList.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import { weekOf } from '@/lib/dates'
import { useFeedback } from '@/lib/feedback'
import { today } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import { residentsOfWeek, type Duty, type Tenancy } from '@/views/cleaning/cleaning'

const props = defineProps<{ duties: Duty[]; tenancies: Tenancy[] }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({
  week_start: today(),
  weeks: 8 as number | null,
  duty_type_id: null as number | null,
  people_per_week: 1 as number | null,
  user_ids: [] as number[],
})
const people = computed(() => residentsOfWeek(props.tenancies, weekOf(form.week_start, session.weekStartsOn)))

watch(visible, (open) => {
  if (!open) return
  form.week_start = weekOf(today(), session.weekStartsOn)
  form.duty_type_id = props.duties.find((d) => d.is_default)?.id ?? props.duties[0]?.id ?? null
})

async function generate() {
  busy.value = true
  try {
    await call(
      api.POST('/api/apartments/{apartment_id}/cleaning-slots/generate-rotation/', {
        params: { path: { apartment_id: session.apartmentId! } },
        body: {
          week_start: weekOf(form.week_start, session.weekStartsOn),
          weeks: form.weeks ?? 1,
          duty_type_id: form.duty_type_id!,
          people_per_week: form.people_per_week ?? 1,
          user_ids: form.user_ids.length ? form.user_ids : null,
        },
      }),
    )
    visible.value = false
    feedback.done(t('cleaning.rotationDone'))
    emit('saved')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('cleaning.rotation')" width="sm">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="generate">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.fromWeek') }}
        <input v-model="form.week_start" type="date" required class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.weeks') }}
        <UiNumber v-model="form.weeks" :min="1" :max="53" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.duty') }}
        <UiSelect v-model="form.duty_type_id" :options="duties.map((o) => ({ value: o.id, label: o.name }))" required />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.perWeek') }}
        <UiNumber v-model="form.people_per_week" :min="1" :max="10" />
      </label>
      <fieldset class="flex flex-col gap-1.5 sm:col-span-2">
        <legend class="mb-1.5 text-sm font-medium">
          {{ t('cleaning.order') }}
        </legend>
        <UiCheckList v-model="form.user_ids" :options="people.map((o) => ({ value: o.id, label: o.display_name }))" />
        <p class="text-xs text-muted">
          {{ t('cleaning.rotationHint') }}
        </p>
      </fieldset>
      <div class="flex justify-end gap-2 sm:col-span-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!form.duty_type_id">
          {{ t('cleaning.generate') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
