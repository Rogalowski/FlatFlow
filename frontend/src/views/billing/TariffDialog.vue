<script setup lang="ts">
/** A tariff version of a utility: validity, VAT (entered in percent), conversion, split, net prices. */
import { Plus, Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import DecimalInput from '@/components/DecimalInput.vue'
import { shift } from '@/lib/decimal'
import { useFeedback } from '@/lib/feedback'
import { today } from '@/lib/format'
import { useSessionStore } from '@/stores/session'

type Tariff = Schemas['TariffOut']
const KINDS = ['VARIABLE_UNIT', 'FIXED_MONTHLY_PRORATED', 'FIXED_MONTHLY_FLAT', 'PER_PERSON'] as const
const SPLITS = ['EQUAL', 'BY_ROOM_WEIGHT', 'PER_PERSON'] as const
type Kind = (typeof KINDS)[number]
type Split = (typeof SPLITS)[number]

const props = defineProps<{ utilityId: number; tariff?: Tariff | null; from?: Tariff | null }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const kinds = computed(() => KINDS.map((value) => ({ value, label: t(`tariffs.kindOf.${value}`) })))
const splits = computed(() => SPLITS.map((value) => ({ value, label: t(`billing.split.${value}`) })))

interface Row {
  name: string
  component_type: Kind
  unit_price_net: string
}
const form = reactive({
  name: '',
  valid_from: today(),
  valid_to: '',
  vat_percent: '23',
  conversion_factor: '1',
  split_method: 'EQUAL' as Split,
  is_template: false,
  components: [] as Row[],
})

/** The 1st of the month after the later of today and the source's start (G6 of stage 6). */
function nextMonthStart(source: Tariff): string {
  const base = source.valid_from > today() ? source.valid_from : today()
  const [year, month] = base.split('-').map(Number) as [number, number]
  return month === 12 ? `${year + 1}-01-01` : `${year}-${String(month + 1).padStart(2, '0')}-01`
}

watch(visible, (open) => {
  if (!open) return
  // Editing a version, or a new one: empty, or with everything of `from` ("new version from")
  const v = props.tariff ?? props.from
  Object.assign(form, {
    name: v?.name ?? '',
    valid_from: props.tariff?.valid_from ?? (props.from ? nextMonthStart(props.from) : today()),
    valid_to: props.tariff?.valid_to ?? '',
    vat_percent: v ? shift(v.vat_rate, 2) : '23',
    conversion_factor: v?.conversion_factor ?? '1',
    split_method: (v?.split_method as Split) ?? 'EQUAL',
    is_template: props.tariff?.is_template ?? false,
    components: (v?.components ?? []).map((c) => ({
      name: c.name,
      component_type: c.component_type as Kind,
      unit_price_net: c.unit_price_net,
    })),
  })
  if (!form.components.length) addRow()
})

function addRow() {
  form.components.push({ name: '', component_type: 'VARIABLE_UNIT', unit_price_net: '' })
}

async function save() {
  const fields = {
    name: form.name.trim(),
    valid_from: form.valid_from,
    valid_to: form.valid_to || null,
    vat_rate: shift(form.vat_percent || '0', -2),
    conversion_factor: form.conversion_factor || '1',
    split_method: form.split_method,
    is_template: form.is_template,
    components: form.components.map((c, i) => ({ ...c, name: c.name.trim(), sort_order: i })),
  }
  const apartment_id = session.apartmentId!
  busy.value = true
  try {
    if (props.tariff) {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/tariffs/{tariff_id}/', {
          params: { path: { apartment_id, tariff_id: props.tariff.id } },
          body: fields,
        }),
      )
    } else {
      await call(
        api.POST('/api/apartments/{apartment_id}/tariffs/', {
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
  <UiDialog v-model:visible="visible" :header="tariff ? t('tariffs.editTariff') : from ? t('tariffs.newVersion') : t('tariffs.addTariff')" width="lg">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <p v-if="from && !tariff" class="text-sm text-muted">
        {{ t('tariffs.newVersionHint', { name: from.name }) }}
      </p>
      <div class="grid gap-4 sm:grid-cols-3">
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-3">
          {{ t('tariffs.name') }}
          <input v-model="form.name" required maxlength="80" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.validFrom') }}
          <input v-model="form.valid_from" type="date" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.validTo') }}
          <input v-model="form.valid_to" type="date" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.vatPercent') }}
          <DecimalInput v-model="form.vat_percent" required />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.conversion') }}
          <DecimalInput v-model="form.conversion_factor" :scale="5" />
        </label>
        <label v-if="!session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('tariffs.split') }}
          <UiSelect v-model="form.split_method" :options="splits" />
        </label>
      </div>

      <fieldset class="flex flex-col gap-2">
        <legend class="mb-1 text-sm font-medium">
          {{ t('tariffs.components') }}
        </legend>
        <div v-for="(row, i) in form.components" :key="i" class="grid grid-cols-[1fr_auto] gap-2 sm:grid-cols-[1fr_14rem_8rem_auto]">
          <input v-model="row.name" required maxlength="80" :placeholder="t('tariffs.componentName')" class="field col-span-2 sm:col-span-1">
          <UiSelect v-model="row.component_type" :options="kinds" />
          <DecimalInput v-model="row.unit_price_net" :scale="6" required :placeholder="t('tariffs.netPrice')" />
          <UiButton variant="danger" icon :aria-label="t('common.delete')" :disabled="form.components.length === 1" @click="form.components.splice(i, 1)">
            <Trash2 class="size-4" />
          </UiButton>
        </div>
        <UiButton variant="ghost" size="sm" class="self-start" @click="addRow">
          <Plus class="size-4" />
          {{ t('tariffs.addComponent') }}
        </UiButton>
      </fieldset>

      <label class="flex items-center gap-2 text-sm">
        <input v-model="form.is_template" type="checkbox" class="check">
        {{ t('tariffs.template') }}
      </label>
      <div class="flex justify-end gap-2">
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
