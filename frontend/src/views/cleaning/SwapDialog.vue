<script setup lang="ts">
/** Ask a co-resident to take over my duty, optionally in exchange for one of theirs; they decide. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import { day } from '@/lib/format'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'
import { residentsOfWeek, type Assignment, type Slot, type Tenancy } from '@/views/cleaning/cleaning'

const props = defineProps<{ assignment: Assignment | null; slots: Slot[]; tenancies: Tenancy[] }>()
const emit = defineEmits<{ sent: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({ target_user_id: null as number | null, target_assignment_id: null as number | null, message: '' })

const people = computed(() =>
  props.assignment
    ? residentsOfWeek(props.tenancies, props.assignment.week_start).filter(
        (p) => !props.assignment!.users.some((u) => u.id === p.id),
      )
    : [],
)
/** Their pending duties (that are theirs and not mine) I could take in exchange. */
const offers = computed(() => [
  { value: null, label: t('cleaning.noExchange') },
  ...props.slots
    .flatMap((s) => s.assignments)
    .filter(
      (a) =>
        a.status === 'PENDING' &&
        a.users.some((u) => u.id === form.target_user_id) &&
        !a.users.some((u) => u.id === session.me?.id),
    )
    .map((a) => ({ value: a.id, label: `${a.duty_name} (${day(a.assigned_date ?? a.week_start)})` })),
])

watch(visible, (open) => {
  if (open) Object.assign(form, { target_user_id: people.value[0]?.id ?? null, target_assignment_id: null, message: '' })
})
watch(
  () => form.target_user_id,
  () => (form.target_assignment_id = null),
)

async function send() {
  busy.value = true
  try {
    await call(
      api.POST('/api/cleaning-swaps/', {
        body: {
          source_assignment_id: props.assignment!.id,
          target_user_id: form.target_user_id!,
          target_assignment_id: form.target_assignment_id,
          message: form.message.trim(),
        },
      }),
    )
    visible.value = false
    feedback.done(t('cleaning.swapSent'))
    emit('sent')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('cleaning.proposeSwap')" width="sm">
    <form class="flex flex-col gap-4" @submit.prevent="send">
      <p class="text-sm text-muted">
        {{ t('cleaning.swapHint', { duty: assignment?.duty_name }) }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.swapWith') }}
        <UiSelect v-model="form.target_user_id" :options="people.map((o) => ({ value: o.id, label: o.display_name }))" required />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.inExchange') }}
        <UiSelect v-model="form.target_assignment_id" :options="offers" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('cleaning.message') }}
        <input v-model="form.message" maxlength="300" class="field">
      </label>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!form.target_user_id">
          {{ t('cleaning.sendSwap') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
