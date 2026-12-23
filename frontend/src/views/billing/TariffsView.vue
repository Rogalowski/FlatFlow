<script setup lang="ts">
/**
 * Utilities with their meters and tariff versions. The owner adds, edits, deactivates and clones;
 * a participant sees the rates (full transparency, spec section 3).
 */
import { CalendarPlus, Copy, Pencil, Plus, Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import { isLocale } from '@/i18n'
import { sameDecimal, shift } from '@/lib/decimal'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, quantity, rate, today, unitLabel } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'
import MeterDialog from '@/views/billing/MeterDialog.vue'
import TariffDialog from '@/views/billing/TariffDialog.vue'
import UtilityDialog from '@/views/billing/UtilityDialog.vue'

type Utility = Schemas['UtilityOut']
type Meter = Schemas['MeterOut']
type Tariff = Schemas['TariffOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const owner = computed(() => session.canManage('BILLING'))

const catalog = useLoad(async () => {
  const path = { apartment_id: session.apartmentId! }
  const [utilities, meters, tariffs] = await Promise.all([
    call(api.GET('/api/apartments/{apartment_id}/utilities/', { params: { path } })),
    call(api.GET('/api/apartments/{apartment_id}/meters/', { params: { path } })),
    call(api.GET('/api/apartments/{apartment_id}/tariffs/', { params: { path } })),
  ])
  return { utilities, meters, tariffs }
})
watch(() => session.apartmentId, catalog.reload, { immediate: true })

/** A participant sees the versions valid today; the owner sees all of them, newest first. */
const groups = computed(() => {
  const data = catalog.data.value
  if (!data) return []
  const now = today()
  return data.utilities
    .filter((u) => owner.value || u.is_active)
    .map((u) => ({
      utility: u,
      meters: data.meters.filter((m) => m.utility_service_id === u.id && (owner.value || m.is_active)),
      tariffs: data.tariffs
        .filter((v) => v.utility_service_id === u.id)
        .filter((v) => owner.value || (!v.is_template && v.valid_from <= now && (!v.valid_to || v.valid_to >= now)))
        .sort((a, b) => b.valid_from.localeCompare(a.valid_from)),
    }))
})

const utilityDialog = ref(false)
const utility = ref<Utility | null>(null)
const meterDialog = ref(false)
const meter = ref<Meter | null>(null)
const tariffDialog = ref(false)
const tariff = ref<Tariff | null>(null)
const source = ref<Tariff | null>(null)
const forUtility = ref(0)
const cloning = ref<Tariff | null>(null)
const clone = reactive({ valid_from: today(), name: '' })

function editUtility(u: Utility | null) {
  utility.value = u
  utilityDialog.value = true
}
function editMeter(utilityId: number, m: Meter | null) {
  forUtility.value = utilityId
  meter.value = m
  meterDialog.value = true
}
function editTariff(utilityId: number, v: Tariff | null) {
  forUtility.value = utilityId
  tariff.value = v
  source.value = null
  tariffDialog.value = true
}
/** A new version from a date with everything of ``v``: change only what changed (G6). */
function newVersion(utilityId: number, v: Tariff) {
  forUtility.value = utilityId
  tariff.value = null
  source.value = v
  tariffDialog.value = true
}
function startClone(v: Tariff) {
  cloning.value = v
  Object.assign(clone, { valid_from: today(), name: '' })
}

async function saveClone() {
  const source = cloning.value!
  cloning.value = null
  try {
    await call(
      api.POST('/api/apartments/{apartment_id}/tariffs/{tariff_id}/clone/', {
        params: { path: { apartment_id: session.apartmentId!, tariff_id: source.id } },
        body: { valid_from: clone.valid_from, ...(clone.name.trim() ? { name: clone.name.trim() } : {}) },
      }),
    )
    await catalog.reload()
  } catch (error) {
    feedback.fail(error)
  }
}

function remove(message: string, request: () => Promise<unknown>) {
  confirm.require({
    message,
    accept: async () => {
      try {
        await request()
        await catalog.reload()
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}

const apartmentPath = computed(() => ({ apartment_id: session.apartmentId! }))
const deleteUtility = (u: Utility) =>
  remove(t('tariffs.deleteUtility', { name: u.name }), () =>
    call(api.DELETE('/api/apartments/{apartment_id}/utilities/{service_id}/', { params: { path: { ...apartmentPath.value, service_id: u.id } } })),
  )
const deleteMeter = (m: Meter) =>
  remove(t('tariffs.deleteMeter', { name: m.name }), () =>
    call(api.DELETE('/api/apartments/{apartment_id}/meters/{meter_id}/', { params: { path: { ...apartmentPath.value, meter_id: m.id } } })),
  )
const deleteTariff = (v: Tariff) =>
  remove(t('tariffs.deleteTariff', { name: v.name }), () =>
    call(api.DELETE('/api/apartments/{apartment_id}/tariffs/{tariff_id}/', { params: { path: { ...apartmentPath.value, tariff_id: v.id } } })),
  )

function price(c: Schemas['ComponentOut'], u: Utility): string {
  return `${rate(c.unit_price_net, lang.value)} ${t(`tariffs.per.${c.component_type}`, { unit: unitLabel(u.unit) || t('tariffs.unitWord') })}`
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('tariffs.title')" :description="t('pages.tariffs')" photo="lamp">
      <template v-if="owner" #default>
        <UiButton @click="editUtility(null)">
          <Plus class="size-4" />
          {{ t('tariffs.addUtility') }}
        </UiButton>
      </template>
    </PageHeader>

    <UiSkeleton v-if="catalog.loading.value && !catalog.data.value" height="12rem" />
    <p v-else-if="catalog.error.value" class="text-sm text-alert">
      {{ errorMessage(catalog.error.value) }}
    </p>
    <div v-else-if="!groups.length" class="card">
      <EmptyState :title="t('tariffs.empty')" />
    </div>

    <article v-for="g in groups" :key="g.utility.id" class="card p-5" :class="g.utility.is_active ? '' : 'opacity-60'">
      <header class="mb-3 flex flex-wrap items-center gap-2">
        <h2 class="font-semibold">
          {{ g.utility.name }}
        </h2>
        <span class="text-xs text-muted">
          {{ t(`tariffs.code.${g.utility.code}`) }}<template v-if="g.utility.unit">
            · {{ unitLabel(g.utility.unit) }}
          </template><template v-if="g.utility.allow_opt_out && !session.isFamily">
            · {{ t('tariffs.optOut') }}
          </template><template v-if="!g.utility.is_active">
            · {{ t('tariffs.inactive') }}
          </template>
        </span>
        <div v-if="owner" class="ml-auto flex">
          <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="editUtility(g.utility)">
            <Pencil class="size-4" />
          </UiButton>
          <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="deleteUtility(g.utility)">
            <Trash2 class="size-4" />
          </UiButton>
        </div>
      </header>

      <div v-if="g.utility.is_metered" class="mb-4">
        <div class="mb-1 flex items-center justify-between">
          <h3 class="text-sm font-semibold text-muted">
            {{ t('tariffs.meters') }}
          </h3>
          <UiButton v-if="owner" variant="ghost" size="sm" @click="editMeter(g.utility.id, null)">
            {{ t('tariffs.addMeter') }}
          </UiButton>
        </div>
        <p v-if="!g.meters.length" class="text-sm text-muted">
          {{ t('billing.noMeters') }}
        </p>
        <ul class="divide-y divide-line text-sm">
          <li v-for="m in g.meters" :key="m.id" class="flex items-center gap-3 py-1.5" :class="m.is_active ? '' : 'text-muted'">
            <span class="font-medium">{{ m.name }}</span>
            <span v-if="m.serial_number" class="text-xs text-muted">{{ m.serial_number }}</span>
            <span v-if="!m.is_active" class="text-xs">{{ t('tariffs.replacedOn', { date: day(m.replaced_at) }) }}</span>
            <div v-if="owner" class="ml-auto flex">
              <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="editMeter(g.utility.id, m)">
                <Pencil class="size-4" />
              </UiButton>
              <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="deleteMeter(m)">
                <Trash2 class="size-4" />
              </UiButton>
            </div>
          </li>
        </ul>
      </div>

      <div class="mb-1 flex items-center justify-between">
        <h3 class="text-sm font-semibold text-muted">
          {{ t('tariffs.versions') }}
        </h3>
        <UiButton v-if="owner" variant="ghost" size="sm" @click="editTariff(g.utility.id, null)">
          {{ t('tariffs.addTariff') }}
        </UiButton>
      </div>
      <p v-if="!g.tariffs.length" class="text-sm text-muted">
        {{ t('tariffs.noTariffs') }}
      </p>
      <div v-for="v in g.tariffs" :key="v.id" class="mt-2 rounded-lg border border-line p-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="font-medium">{{ v.name }}</span>
          <span class="text-xs text-muted">
            {{ t('tariffs.validRange', { from: day(v.valid_from), to: v.valid_to ? day(v.valid_to) : '…' }) }}
            · {{ t('tariffs.vat', { rate: quantity(shift(v.vat_rate, 2), lang) }) }}
            <template v-if="!session.isFamily">· {{ t(`billing.split.${v.split_method}`) }}</template>
            <template v-if="!sameDecimal(v.conversion_factor, '1')">· {{ t('tariffs.factor', { value: quantity(v.conversion_factor, lang) }) }}</template>
            <template v-if="v.is_template">· {{ t('tariffs.template') }}</template>
          </span>
          <div v-if="owner" class="ml-auto flex">
            <UiButton v-if="!v.is_template && !v.valid_to" variant="ghost" size="sm" icon :aria-label="t('tariffs.newVersion')" :title="t('tariffs.newVersion')" @click="newVersion(g.utility.id, v)">
              <CalendarPlus class="size-4" />
            </UiButton>
            <UiButton variant="ghost" size="sm" icon :aria-label="t('tariffs.clone')" @click="startClone(v)">
              <Copy class="size-4" />
            </UiButton>
            <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="editTariff(g.utility.id, v)">
              <Pencil class="size-4" />
            </UiButton>
            <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="deleteTariff(v)">
              <Trash2 class="size-4" />
            </UiButton>
          </div>
        </div>
        <ul class="mt-2 text-sm">
          <li v-for="c in v.components" :key="c.id" class="num flex justify-between gap-3 py-0.5">
            <span>{{ c.name }}</span>
            <span class="text-muted">{{ price(c, g.utility) }}</span>
          </li>
        </ul>
      </div>
    </article>

    <UtilityDialog v-model:visible="utilityDialog" :utility="utility" @saved="catalog.reload" />
    <MeterDialog v-model:visible="meterDialog" :utility-id="forUtility" :meter="meter" @saved="catalog.reload" />
    <TariffDialog v-model:visible="tariffDialog" :utility-id="forUtility" :tariff="tariff" :from="source" @saved="catalog.reload" />
    <UiDialog :visible="cloning !== null" :header="t('tariffs.clone')" width="sm" @update:visible="(open) => { if (!open) cloning = null }">
      <form class="flex flex-col gap-4" @submit.prevent="saveClone">
        <p class="text-sm text-muted">
          {{ t('tariffs.cloneHint', { name: cloning?.name }) }}
        </p>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.validFrom') }}
          <input v-model="clone.valid_from" type="date" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('tariffs.name') }}
          <input v-model="clone.name" maxlength="80" :placeholder="cloning?.name" class="field">
        </label>
        <div class="flex justify-end gap-2">
          <UiButton variant="ghost" @click="cloning = null">
            {{ t('common.cancel') }}
          </UiButton>
          <UiButton type="submit">
            {{ t('tariffs.clone') }}
          </UiButton>
        </div>
      </form>
    </UiDialog>
  </section>
</template>
