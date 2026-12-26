<script setup lang="ts">
/** Whether a duty is done: everybody sees it, the people it is given to tick it off here at once
 *  (and take it back). Who runs the rota changes the others' duties in the dialog of the duty. */
import { Circle, CircleCheck } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, isOffline } from '@/api/client'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'
import type { Assignment } from '@/views/cleaning/cleaning'

const props = defineProps<{ duty: Assignment }>()
/** The calendar has to be loaded again: the duty is saved, or it is not what it was here. */
const emit = defineEmits<{ changed: [] }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const mine = computed(() => props.duty.users.some((u) => u.id === session.me?.id))
const done = ref(props.duty.status === 'DONE')
const saving = ref(false)
watch(
  () => props.duty,
  (duty) => {
    if (!saving.value) done.value = duty.status === 'DONE'
  },
)

async function save() {
  saving.value = true
  try {
    await call(
      api.PATCH('/api/cleaning-assignments/{assignment_id}/status/', {
        params: { path: { assignment_id: props.duty.id } },
        body: { status: done.value ? 'DONE' : 'PENDING' },
      }),
    )
    emit('changed')
  } catch (error) {
    done.value = props.duty.status === 'DONE'
    feedback.fail(error)
    // Without a connection there is nothing to load: the calendar stays as it is
    if (!isOffline(error)) emit('changed')
  } finally {
    saving.value = false
  }
}

/** One change at a time. Not `disabled`: that would take the focus away from the box. */
function click(event: Event) {
  if (saving.value) event.preventDefault()
}
</script>

<template>
  <label v-if="mine" class="flex shrink-0 cursor-pointer items-center justify-center" :title="t('cleaning.markDone')">
    <input v-model="done" type="checkbox" class="check" :aria-busy="saving" :aria-label="`${duty.duty_name}: ${t('cleaning.markDone')}`" @click="click" @change="save">
  </label>
  <span v-else class="flex shrink-0 items-center justify-center" role="img" :aria-label="t(`status.${duty.status}`)" :title="t(`status.${duty.status}`)">
    <component :is="done ? CircleCheck : Circle" class="size-4" :class="done ? 'text-ok' : 'text-muted'" />
  </span>
</template>
