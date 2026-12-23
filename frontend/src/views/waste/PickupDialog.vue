<script setup lang="ts">
/** One collection: move it to another day (a public holiday), remove it, or remove every coming
 *  one of its kind before a new timetable. */
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import WasteName from '@/components/WasteName.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { day, today } from '@/lib/format'
import { lastDay, type Pickup } from '@/lib/waste'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ pickup: Pickup | null; sameKind: number }>()
const visible = defineModel<boolean>('visible', { required: true })
const emit = defineEmits<{ saved: [] }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const busy = ref(false)
const date = ref('')
watch(visible, () => (date.value = props.pickup?.date ?? ''))

const name = computed(() => (props.pickup ? props.pickup.label || t(`waste.fraction.${props.pickup.fraction}`) : ''))

async function run(action: () => Promise<unknown>) {
  busy.value = true
  try {
    await action()
    visible.value = false
    emit('saved')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

function path(pickup: Pickup) {
  return { params: { path: { apartment_id: session.apartmentId!, pickup_id: pickup.id } } }
}

function move() {
  const { pickup } = props
  if (pickup) void run(() => call(api.PATCH('/api/apartments/{apartment_id}/waste/{pickup_id}/', { ...path(pickup), body: { date: date.value } })))
}

function remove() {
  const { pickup } = props
  if (!pickup) return
  confirm.require({
    message: t('waste.removeConfirm', { name: name.value, date: day(pickup.date) }),
    accept: () => run(() => call(api.DELETE('/api/apartments/{apartment_id}/waste/{pickup_id}/', path(pickup)))),
  })
}

function clear() {
  const { pickup } = props
  if (!pickup) return
  confirm.require({
    message: t('waste.clearConfirm', { name: name.value, n: props.sameKind }),
    accept: () =>
      run(() =>
        call(
          api.DELETE('/api/apartments/{apartment_id}/waste/', {
            params: { path: { apartment_id: session.apartmentId! }, query: { fraction: pickup.fraction, label: pickup.label } },
          }),
        ),
      ),
  })
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('waste.change')" width="sm">
    <form v-if="pickup" class="flex flex-col gap-4" @submit.prevent="move">
      <WasteName :fraction="pickup.fraction" :label="pickup.label" class="font-semibold" />
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('waste.day') }}
        <input v-model="date" type="date" required :min="today()" :max="lastDay(today())" class="field">
      </label>
      <div class="flex flex-wrap justify-end gap-2">
        <UiButton variant="danger" class="mr-auto" :disabled="busy" @click="remove">
          {{ t('waste.remove') }}
        </UiButton>
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="date === pickup.date">
          {{ t('common.save') }}
        </UiButton>
      </div>
      <div v-if="sameKind > 1" class="border-t border-line pt-4">
        <UiButton variant="danger" size="sm" :disabled="busy" @click="clear">
          {{ t('waste.clear', { n: sameKind }) }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
