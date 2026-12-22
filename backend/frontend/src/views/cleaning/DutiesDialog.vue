<script setup lang="ts">
/** Owner: the catalogue of duties / zones (name, colour, default, active). */
import { Trash2 } from '@lucide/vue'
import { reactive } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'
import type { Duty } from '@/views/cleaning/cleaning'

defineProps<{ duties: Duty[] }>()
const emit = defineEmits<{ changed: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const fresh = reactive({ name: '', color_hex: '#2D6A4F' })

const path = () => ({ apartment_id: session.apartmentId! })

async function change(request: Promise<unknown>): Promise<boolean> {
  try {
    await request
    emit('changed')
    return true
  } catch (error) {
    feedback.fail(error)
    return false
  }
}

type DutyChange = { name?: string; color_hex?: string; is_default?: boolean; is_active?: boolean }

/** Save one field; when the server refuses, the field shows the saved value again. */
async function update(duty: Duty, event: Event, body: DutyChange) {
  const saved = await change(
    call(
      api.PATCH('/api/apartments/{apartment_id}/cleaning-duties/{duty_id}/', {
        params: { path: { ...path(), duty_id: duty.id } },
        body,
      }),
    ),
  )
  if (saved) return
  const field = event.target as HTMLInputElement
  if (field.type === 'checkbox') field.checked = Boolean(body.is_default !== undefined ? duty.is_default : duty.is_active)
  else field.value = body.color_hex !== undefined ? duty.color_hex : duty.name
}

function value(event: Event): HTMLInputElement {
  return event.target as HTMLInputElement
}

async function add() {
  const added = await change(
    call(
      api.POST('/api/apartments/{apartment_id}/cleaning-duties/', {
        params: { path: path() },
        body: { name: fresh.name.trim(), color_hex: fresh.color_hex.toUpperCase() },
      }),
    ),
  )
  if (added) fresh.name = ''
}

function remove(duty: Duty) {
  confirm.require({
    message: t('cleaning.deleteDutyType', { name: duty.name }),
    accept: () =>
      void change(
        call(api.DELETE('/api/apartments/{apartment_id}/cleaning-duties/{duty_id}/', { params: { path: { ...path(), duty_id: duty.id } } })),
      ),
  })
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('cleaning.duties')" width="md">
    <ul class="divide-y divide-line">
      <li v-for="duty in duties" :key="duty.id" class="flex flex-wrap items-center gap-2 py-2">
        <input
          type="color"
          :value="duty.color_hex"
          class="size-9 cursor-pointer rounded-lg border border-line"
          :aria-label="t('cleaning.color')"
          @change="update(duty, $event, { color_hex: value($event).value.toUpperCase() })"
        >
        <input
          :value="duty.name"
          class="field min-w-0 flex-1"
          maxlength="80"
          :aria-label="t('cleaning.duty')"
          @change="update(duty, $event, { name: value($event).value.trim() })"
        >
        <label class="flex items-center gap-1 text-xs">
          <input type="checkbox" class="check" :checked="duty.is_default" @change="update(duty, $event, { is_default: value($event).checked })">
          {{ t('cleaning.default') }}
        </label>
        <label class="flex items-center gap-1 text-xs">
          <input type="checkbox" class="check" :checked="duty.is_active" @change="update(duty, $event, { is_active: value($event).checked })">
          {{ t('tariffs.active') }}
        </label>
        <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="remove(duty)">
          <Trash2 class="size-4" />
        </UiButton>
      </li>
    </ul>
    <form class="mt-3 flex items-center gap-2" @submit.prevent="add">
      <input v-model="fresh.color_hex" type="color" class="size-9 cursor-pointer rounded-lg border border-line" :aria-label="t('cleaning.color')">
      <input v-model="fresh.name" class="field flex-1" required maxlength="80" :placeholder="t('cleaning.newDuty')">
      <UiButton type="submit">
        {{ t('common.add') }}
      </UiButton>
    </form>
  </UiDialog>
</template>
