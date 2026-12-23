<script setup lang="ts">
/**
 * Add or edit a utility of a draft period: the meter readings (the reading "before" is suggested
 * from the last one but stays editable, with a soft warning when it differs), or a manual
 * quantity, an optional tariff version, cost override and split method.
 */
import { TriangleAlert } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import DecimalInput from '@/components/DecimalInput.vue'
import { isLocale } from '@/i18n'
import { sameDecimal } from '@/lib/decimal'
import { useFeedback } from '@/lib/feedback'
import { day, quantity } from '@/lib/format'
import { useSessionStore } from '@/stores/session'

type Period = Schemas['PeriodOut']
type Entry = Schemas['EntryOut']

const props = defineProps<{ period: Period; entry?: Entry | null }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))

const utilities = ref<Schemas['UtilityOut'][]>([])
const meters = ref<Schemas['MeterOut'][]>([])
const tariffs = ref<Schemas['TariffOut'][]>([])
const suggestions = ref<Schemas['SuggestionOut'][]>([])
const busy = ref(false)
const loading = ref(false)

interface ReadingRow {
  meter_id: number
  name: string
  value_before: string
  value_after: string
  suggested: string | null
}

const form = reactive({
  utility_service_id: null as number | null,
  tariff_version_id: null as number | null,
  manual_quantity: '',
  override_cost_gross: '',
  split_method_override: null as string | null,
  readings: [] as ReadingRow[],
})

const SPLITS = ['EQUAL', 'BY_ROOM_WEIGHT', 'PER_PERSON'] as const
const splits = computed(() => SPLITS.map((value) => ({ value, label: t(`billing.split.${value}`) })))
const service = computed(() => utilities.value.find((u) => u.id === form.utility_service_id) ?? null)
const choices = computed(() =>
  utilities.value.filter(
    (u) =>
      u.is_active &&
      (u.id === props.entry?.utility_service_id ||
        !props.period.entries.some((e) => e.utility_service_id === u.id)),
  ),
)
const tariffChoices = computed(() => tariffs.value.filter((v) => v.utility_service_id === form.utility_service_id && !v.is_template))

function readingsFor(serviceId: number | null): ReadingRow[] {
  if (serviceId === null) return []
  const existing = props.entry?.readings ?? []
  return meters.value
    .filter((m) => m.utility_service_id === serviceId && (m.is_active || existing.some((r) => r.meter_id === m.id)))
    .map((m) => {
      const saved = existing.find((r) => r.meter_id === m.id)
      const suggested = suggestions.value.find((s) => s.meter_id === m.id)?.value_before ?? null
      return {
        meter_id: m.id,
        name: m.name,
        value_before: saved?.value_before ?? suggested ?? '',
        value_after: saved?.value_after ?? '',
        suggested,
      }
    })
}

watch(visible, async (open) => {
  if (!open) return
  // Nothing of the previously edited utility stays on screen while the lists load
  loading.value = true
  form.readings = []
  suggestions.value = []
  const e = props.entry
  Object.assign(form, {
    utility_service_id: e?.utility_service_id ?? null,
    tariff_version_id: e?.tariff_version_id ?? null,
    manual_quantity: e?.manual_quantity ?? '',
    override_cost_gross: e?.override_cost_gross ?? '',
    split_method_override: e?.split_method_override || null,
  })
  const apartment = { apartment_id: session.apartmentId! }
  try {
    ;[utilities.value, meters.value, tariffs.value, suggestions.value] = await Promise.all([
      call(api.GET('/api/apartments/{apartment_id}/utilities/', { params: { path: apartment } })),
      call(api.GET('/api/apartments/{apartment_id}/meters/', { params: { path: apartment } })),
      call(api.GET('/api/apartments/{apartment_id}/tariffs/', { params: { path: apartment } })),
      call(
        api.GET('/api/apartments/{apartment_id}/billing-periods/{period_id}/reading-suggestions/', {
          params: { path: { ...apartment, period_id: props.period.id } },
        }),
      ),
    ])
  } catch (error) {
    feedback.fail(error)
    visible.value = false
    return
  } finally {
    loading.value = false
  }
  form.utility_service_id ??= choices.value[0]?.id ?? null
  form.readings = readingsFor(form.utility_service_id)
})

/** Only a choice made in the dialog (not filling it in) resets the readings and the tariff. */
function chooseUtility() {
  form.readings = readingsFor(form.utility_service_id)
  form.tariff_version_id = null
}

async function save() {
  const readings = service.value?.is_metered
    ? form.readings.map((r) => ({ meter_id: r.meter_id, value_before: r.value_before || null, value_after: r.value_after }))
    : []
  const fields = {
    tariff_version_id: form.tariff_version_id,
    manual_quantity: form.manual_quantity || null,
    override_cost_gross: form.override_cost_gross || null,
    split_method_override: (form.split_method_override as (typeof SPLITS)[number] | null) ?? null,
  }
  const path = { apartment_id: session.apartmentId!, period_id: props.period.id }
  busy.value = true
  try {
    if (props.entry) {
      const { tariff_version_id, ...rest } = fields
      await call(
        api.PATCH('/api/apartments/{apartment_id}/billing-periods/{period_id}/entries/{entry_id}/', {
          params: { path: { ...path, entry_id: props.entry.id } },
          body: { ...rest, ...(tariff_version_id ? { tariff_version_id } : {}), readings },
        }),
      )
    } else {
      await call(
        api.POST('/api/apartments/{apartment_id}/billing-periods/{period_id}/entries/', {
          params: { path },
          body: { utility_service_id: form.utility_service_id!, ...fields, readings },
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
  <UiDialog v-model:visible="visible" :header="entry ? t('billing.editEntry') : t('billing.addEntry')" width="lg">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.utility') }}
        <UiSelect v-model="form.utility_service_id" :options="choices.map((o) => ({ value: o.id, label: o.name }))" :disabled="!!entry" required @change="chooseUtility" />
      </label>

      <fieldset v-if="service?.is_metered" class="flex flex-col gap-3">
        <legend class="mb-1 text-sm font-medium">
          {{ t('billing.readings') }}
          <span v-if="period.reading_date" class="font-normal text-muted">({{ t('billing.readOn', { date: day(period.reading_date) }) }})</span>
        </legend>
        <p v-if="loading" class="text-sm text-muted">
          {{ t('common.loading') }}
        </p>
        <p v-else-if="!form.readings.length" class="text-sm text-muted">
          {{ t('billing.noMeters') }}
        </p>
        <div v-for="row in form.readings" :key="row.meter_id" class="grid grid-cols-2 gap-2 rounded-lg border border-line p-3">
          <p class="col-span-2 text-sm font-medium">
            {{ row.name }}
          </p>
          <label class="flex flex-col gap-1 text-xs text-muted">
            {{ t('billing.before') }}
            <DecimalInput v-model="row.value_before" :scale="3" />
          </label>
          <label class="flex flex-col gap-1 text-xs text-muted">
            {{ t('billing.after') }}
            <DecimalInput v-model="row.value_after" :scale="3" required />
          </label>
          <p
            v-if="row.suggested !== null && row.value_before && !sameDecimal(row.value_before, row.suggested)"
            class="col-span-2 flex items-start gap-1.5 text-xs text-warn"
          >
            <TriangleAlert class="size-4 shrink-0" />
            {{ t('billing.gapWarning', { value: quantity(row.suggested, lang) }) }}
          </p>
        </div>
      </fieldset>

      <div class="grid gap-4 sm:grid-cols-2">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('billing.manualQuantity') }}
          <DecimalInput v-model="form.manual_quantity" :scale="3" :placeholder="t('common.optional')" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('billing.overrideCost') }}
          <DecimalInput v-model="form.override_cost_gross" :placeholder="t('common.optional')" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('billing.tariff') }}
          <UiSelect v-model="form.tariff_version_id" :options="tariffChoices.map((o) => ({ value: o.id, label: o.name }))" :placeholder="t('billing.tariffAuto')" :clearable="!entry" />
        </label>
        <label v-if="!session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('billing.splitOverride') }}
          <UiSelect v-model="form.split_method_override" :options="splits" :placeholder="t('billing.splitFromTariff')" />
        </label>
      </div>

      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="loading || !form.utility_service_id">
          {{ t('common.save') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
