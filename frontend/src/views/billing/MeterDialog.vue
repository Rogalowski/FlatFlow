<script setup lang="ts">
/** Add a meter to a utility or edit one; a replaced meter is deactivated and a new one added. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

type Meter = Schemas['MeterOut']

const props = defineProps<{ utilityId: number; meter?: Meter | null }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const form = reactive({ name: '', serial_number: '', is_active: true, installed_at: '', replaced_at: '' })

watch(visible, (open) => {
  if (!open) return
  const m = props.meter
  Object.assign(form, {
    name: m?.name ?? '',
    serial_number: m?.serial_number ?? '',
    is_active: m?.is_active ?? true,
    installed_at: m?.installed_at ?? '',
    replaced_at: m?.replaced_at ?? '',
  })
})

async function save() {
  const fields = {
    name: form.name.trim(),
    serial_number: form.serial_number.trim(),
    is_active: form.is_active,
    installed_at: form.installed_at || null,
    replaced_at: form.replaced_at || null,
  }
  const apartment_id = session.apartmentId!
  busy.value = true
  try {
    if (props.meter) {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/meters/{meter_id}/', {
          params: { path: { apartment_id, meter_id: props.meter.id } },
          body: fields,
        }),
      )
    } else {
      await call(
        api.POST('/api/apartments/{apartment_id}/meters/', {
          params: { path: { apartment_id } },
          body: { utility_service_id: props.utilityId, ...fields },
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
  <UiDialog v-model:visible="visible" :header="meter ? t('tariffs.editMeter') : t('tariffs.addMeter')" width="sm">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.name') }}
        <input v-model="form.name" required maxlength="80" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.serial') }}
        <input v-model="form.serial_number" maxlength="64" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.installedAt') }}
        <input v-model="form.installed_at" type="date" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.replacedAt') }}
        <input v-model="form.replaced_at" type="date" class="field">
      </label>
      <label class="flex items-center gap-2 text-sm sm:col-span-2">
        <input v-model="form.is_active" type="checkbox" class="check">
        {{ t('tariffs.meterActive') }}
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
