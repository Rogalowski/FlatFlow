<script setup lang="ts">
/** Owner: a resident's opt-outs (e.g. no Internet from a date): they pay 0.00 for that utility. */
import { Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import { day, today } from '@/lib/format'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ tenancy: Schemas['TenancyOut'] | null }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const exclusions = ref<Schemas['ExclusionOut'][]>([])
const utilities = ref<Schemas['UtilityOut'][]>([])
const form = reactive({ utility_service_id: null as number | null, valid_from: today(), valid_to: '', reason: '' })

async function load() {
  const tenancy_id = props.tenancy!.id
  const [list, all] = await Promise.all([
    call(api.GET('/api/tenancies/{tenancy_id}/exclusions/', { params: { path: { tenancy_id } } })),
    call(api.GET('/api/apartments/{apartment_id}/utilities/', { params: { path: { apartment_id: session.apartmentId! } } })),
  ])
  if (props.tenancy?.id !== tenancy_id) return // another person was opened meanwhile
  exclusions.value = list
  utilities.value = all.filter((u) => u.allow_opt_out && u.is_active)
  form.utility_service_id = utilities.value[0]?.id ?? null
}

watch(visible, (open) => {
  if (!open || !props.tenancy) return
  // Nothing of the previous person stays on screen while loading
  exclusions.value = []
  utilities.value = []
  load().catch((error) => {
    feedback.fail(error)
    visible.value = false
  })
})

async function add() {
  try {
    await call(
      api.POST('/api/tenancies/{tenancy_id}/exclusions/', {
        params: { path: { tenancy_id: props.tenancy!.id } },
        body: { utility_service_id: form.utility_service_id!, valid_from: form.valid_from, valid_to: form.valid_to || null, reason: form.reason.trim() },
      }),
    )
    await load()
  } catch (error) {
    feedback.fail(error)
  }
}

async function remove(id: number) {
  try {
    await call(api.DELETE('/api/tenancies/{tenancy_id}/exclusions/{exclusion_id}/', { params: { path: { tenancy_id: props.tenancy!.id, exclusion_id: id } } }))
    await load()
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('settings.exclusionsOf', { name: tenancy?.display_name })" width="md">
    <p v-if="!exclusions.length" class="text-sm text-muted">
      {{ t('settings.noExclusions') }}
    </p>
    <ul class="divide-y divide-line text-sm">
      <li v-for="x in exclusions" :key="x.id" class="flex items-center gap-3 py-2">
        <span class="font-medium">{{ x.utility_service_name }}</span>
        <span class="text-muted">{{ day(x.valid_from) }} – {{ x.valid_to ? day(x.valid_to) : '…' }}</span>
        <span v-if="x.reason" class="text-muted">· {{ x.reason }}</span>
        <UiButton variant="danger" size="sm" icon class="ml-auto" :aria-label="t('common.delete')" @click="remove(x.id)">
          <Trash2 class="size-4" />
        </UiButton>
      </li>
    </ul>
    <p v-if="!utilities.length" class="mt-3 text-xs text-muted">
      {{ t('settings.noOptOutUtilities') }}
    </p>
    <form v-else class="mt-4 grid gap-2 sm:grid-cols-2" @submit.prevent="add">
      <label class="flex flex-col gap-1 text-xs text-muted sm:col-span-2">
        {{ t('billing.utility') }}
        <UiSelect v-model="form.utility_service_id" :options="utilities.map((o) => ({ value: o.id, label: o.name }))" required />
      </label>
      <label class="flex flex-col gap-1 text-xs text-muted">
        {{ t('tariffs.validFrom') }}
        <input v-model="form.valid_from" type="date" required class="field">
      </label>
      <label class="flex flex-col gap-1 text-xs text-muted">
        {{ t('tariffs.validTo') }}
        <input v-model="form.valid_to" type="date" class="field">
      </label>
      <label class="flex flex-col gap-1 text-xs text-muted sm:col-span-2">
        {{ t('settings.reason') }}
        <input v-model="form.reason" maxlength="200" class="field">
      </label>
      <div class="text-right sm:col-span-2">
        <UiButton size="sm" type="submit">
          {{ t('settings.addExclusion') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
