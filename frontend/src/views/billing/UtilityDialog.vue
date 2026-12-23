<script setup lang="ts">
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

type Utility = Schemas['UtilityOut']
const CODES = ['GAS', 'ELECTRICITY', 'WATER', 'TRASH', 'INTERNET', 'CUSTOM'] as const

const props = defineProps<{ utility?: Utility | null }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const codes = computed(() => CODES.map((value) => ({ value, label: t(`tariffs.code.${value}`) })))
const form = reactive({
  code: 'GAS' as (typeof CODES)[number],
  name: '',
  unit: '',
  is_metered: false,
  allow_opt_out: false,
  sort_order: 0 as number | null,
  is_active: true,
})

watch(visible, (open) => {
  if (!open) return
  const u = props.utility
  Object.assign(form, {
    code: (u?.code as (typeof CODES)[number]) ?? 'GAS',
    name: u?.name ?? '',
    unit: u?.unit ?? '',
    is_metered: u?.is_metered ?? false,
    allow_opt_out: u?.allow_opt_out ?? false,
    sort_order: u?.sort_order ?? 0,
    is_active: u?.is_active ?? true,
  })
})

// A new utility starts as the backend's default: Internet can be opted out of, others not
watch(
  () => form.code,
  (code) => {
    if (!props.utility) form.allow_opt_out = code === 'INTERNET'
  },
)

async function save() {
  const { code, ...fields } = { ...form, name: form.name.trim(), unit: form.unit.trim(), sort_order: form.sort_order ?? 0 }
  const apartment_id = session.apartmentId!
  busy.value = true
  try {
    if (props.utility) {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/utilities/{service_id}/', {
          params: { path: { apartment_id, service_id: props.utility.id } },
          body: fields,
        }),
      )
    } else {
      await call(api.POST('/api/apartments/{apartment_id}/utilities/', { params: { path: { apartment_id } }, body: { code, ...fields } }))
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
  <UiDialog v-model:visible="visible" :header="utility ? t('tariffs.editUtility') : t('tariffs.addUtility')" width="sm">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.kind') }}
        <UiSelect v-model="form.code" :options="codes" :disabled="!!utility" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.name') }}
        <input v-model="form.name" required maxlength="80" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.unit') }}
        <input v-model="form.unit" maxlength="16" :placeholder="t('tariffs.unitHint')" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('tariffs.order') }}
        <UiNumber v-model="form.sort_order" :min="0" :max="1000" />
      </label>
      <label class="flex items-center gap-2 text-sm">
        <input v-model="form.is_metered" type="checkbox" class="check">
        {{ t('tariffs.metered') }}
      </label>
      <label v-if="!session.isFamily" class="flex items-center gap-2 text-sm">
        <input v-model="form.allow_opt_out" type="checkbox" class="check">
        {{ t('tariffs.optOut') }}
      </label>
      <label class="flex items-center gap-2 text-sm">
        <input v-model="form.is_active" type="checkbox" class="check">
        {{ t('tariffs.active') }}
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
