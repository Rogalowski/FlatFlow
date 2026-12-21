<script setup lang="ts">
/** Owner: a duty for the whole week or one day of it, for one or more residents of that week. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiCheckList from '@/components/ui/UiCheckList.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import { addDays } from '@/lib/dates'
import { day } from '@/lib/format'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'
import { residentsOfWeek, weekDays, type Assignment, type Duty, type Slot, type Tenancy } from '@/views/cleaning/cleaning'

const props = defineProps<{
  monday: string
  date: string | null
  week: Slot | null
  assignment: Assignment | null
  duties: Duty[]
  tenancies: Tenancy[]
}>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({ duty_type_id: null as number | null, assigned_date: null as string | null, user_ids: [] as number[], note: '' })

const people = computed(() => residentsOfWeek(props.tenancies, props.monday))
const days = computed(() => [
  { value: null, label: t('cleaning.wholeWeek') },
  ...weekDays(props.monday).map((d) => ({ value: d, label: day(d) })),
])
const activeDuties = computed(() => props.duties.filter((d) => d.is_active || d.id === props.assignment?.duty_type_id))

watch(visible, (open) => {
  if (!open) return
  const a = props.assignment
  Object.assign(form, {
    duty_type_id: a?.duty_type_id ?? props.duties.find((d) => d.is_default)?.id ?? activeDuties.value[0]?.id ?? null,
    assigned_date: a ? a.assigned_date : props.date,
    user_ids: a?.users.map((u) => u.id) ?? [],
    note: a?.note ?? '',
  })
})

async function save() {
  const apartment_id = session.apartmentId!
  const fields = { duty_type_id: form.duty_type_id!, assigned_date: form.assigned_date, user_ids: form.user_ids, note: form.note.trim() }
  busy.value = true
  try {
    if (props.assignment) {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/cleaning-assignments/{assignment_id}/', {
          params: { path: { apartment_id, assignment_id: props.assignment.id } },
          body: fields,
        }),
      )
    } else {
      const slot =
        props.week ??
        (await call(
          api.POST('/api/apartments/{apartment_id}/cleaning-slots/', {
            params: { path: { apartment_id } },
            body: { week_start: props.monday },
          }),
        ))
      await call(
        api.POST('/api/apartments/{apartment_id}/cleaning-slots/{slot_id}/assignments/', {
          params: { path: { apartment_id, slot_id: slot.id } },
          body: fields,
        }),
      )
    }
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
  <UiDialog v-model:visible="visible" :header="assignment ? t('cleaning.editDuty') : t('cleaning.addDuty')" width="sm">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <p class="text-sm text-muted">
        {{ t('cleaning.week', { from: day(monday), to: day(addDays(monday, 6)) }) }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.duty') }}
        <UiSelect v-model="form.duty_type_id" :options="activeDuties.map((o) => ({ value: o.id, label: o.name }))" required />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.when') }}
        <UiSelect v-model="form.assigned_date" :options="days" />
      </label>
      <fieldset class="flex flex-col gap-1.5">
        <legend class="mb-1.5 text-sm font-medium">
          {{ t('cleaning.who') }}
        </legend>
        <UiCheckList v-model="form.user_ids" :options="people.map((o) => ({ value: o.id, label: o.display_name }))" />
      </fieldset>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.note') }}
        <input v-model="form.note" maxlength="200" class="field">
      </label>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!form.duty_type_id || !form.user_ids.length">
          {{ t('common.save') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
