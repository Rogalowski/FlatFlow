<script setup lang="ts">
/** Rooms: area, cost weight (the active rooms add up to 1.0000) and base rent. */
import { Pencil, Plus, Trash2, TriangleAlert } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import DecimalInput from '@/components/DecimalInput.vue'
import { isLocale } from '@/i18n'
import { sameDecimal, sum } from '@/lib/decimal'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { fixed, money, percent, quantity } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

type Room = Schemas['RoomOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const path = computed(() => ({ apartment_id: session.apartmentId! }))

const rooms = useLoad(() => call(api.GET('/api/apartments/{apartment_id}/rooms/', { params: { path: path.value } })))
watch(() => session.apartmentId, rooms.reload, { immediate: true })

/** Sum of the active weights, exact on 4 decimals. */
const weightSum = computed(() => sum((rooms.data.value ?? []).filter((r) => r.is_active).map((r) => r.cost_weight), 4))

const editing = ref(false)
const room = ref<Room | null>(null)
const busy = ref(false)
const form = reactive({ name: '', area_m2: '', cost_weight: '', auto_weight_from_area: false, base_rent_monthly: '', is_active: true })

function edit(r: Room | null) {
  room.value = r
  Object.assign(form, {
    name: r?.name ?? '',
    area_m2: r?.area_m2 ?? '',
    cost_weight: r?.cost_weight ?? '0',
    auto_weight_from_area: r?.auto_weight_from_area ?? false,
    base_rent_monthly: r?.base_rent_monthly ?? '',
    is_active: r?.is_active ?? true,
  })
  editing.value = true
}

async function save() {
  const fields = {
    name: form.name.trim(),
    area_m2: form.area_m2 || null,
    cost_weight: form.cost_weight || '0',
    auto_weight_from_area: form.auto_weight_from_area,
    base_rent_monthly: form.base_rent_monthly || null,
    is_active: form.is_active,
  }
  busy.value = true
  try {
    if (room.value) {
      await call(api.PATCH('/api/apartments/{apartment_id}/rooms/{room_id}/', { params: { path: { ...path.value, room_id: room.value.id } }, body: fields }))
    } else {
      await call(api.POST('/api/apartments/{apartment_id}/rooms/', { params: { path: path.value }, body: fields }))
    }
    editing.value = false
    await rooms.reload()
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

function remove(r: Room) {
  confirm.require({
    message: t('settings.deleteRoom', { name: r.name }),
    accept: async () => {
      try {
        await call(api.DELETE('/api/apartments/{apartment_id}/rooms/{room_id}/', { params: { path: { ...path.value, room_id: r.id } } }))
        await rooms.reload()
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}
</script>

<template>
  <section class="card p-5">
    <div class="mb-3 flex items-center justify-between gap-2">
      <h2 class="font-semibold">
        {{ t('settings.rooms') }}
      </h2>
      <UiButton variant="ghost" size="sm" @click="edit(null)">
        <Plus class="size-4" />
        {{ t('settings.addRoom') }}
      </UiButton>
    </div>
    <p v-if="rooms.error.value" class="text-sm text-alert">
      {{ errorMessage(rooms.error.value) }}
    </p>
    <div class="overflow-x-auto">
      <table class="w-full min-w-[32rem] text-sm">
        <thead class="text-left text-xs text-muted">
          <tr>
            <th class="py-2 font-medium">
              {{ t('settings.room') }}
            </th>
            <th class="py-2 text-right font-medium">
              {{ t('settings.area') }}
            </th>
            <th class="py-2 text-right font-medium">
              {{ t('billing.weight') }}
            </th>
            <th class="py-2 text-right font-medium">
              {{ t('settings.baseRent') }}
            </th>
            <th class="py-2" />
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          <tr v-for="r in rooms.data.value ?? []" :key="r.id" :class="r.is_active ? '' : 'text-muted'">
            <td class="py-2 font-medium">
              {{ r.name }}
            </td>
            <td class="py-2 text-right">
              {{ r.area_m2 ? `${quantity(r.area_m2, lang)} m²` : '—' }}
            </td>
            <td class="py-2 text-right">
              {{ percent(r.cost_weight, lang) }}
            </td>
            <td class="py-2 text-right">
              {{ money(r.base_rent_monthly, lang) }}
            </td>
            <td class="py-1 text-right whitespace-nowrap">
              <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="edit(r)">
                <Pencil class="size-4" />
              </UiButton>
              <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="remove(r)">
                <Trash2 class="size-4" />
              </UiButton>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
    <p
      class="mt-3 flex items-center gap-1.5 text-sm"
      :class="sameDecimal(weightSum, '1') ? 'text-sage' : 'text-warn'"
    >
      <TriangleAlert v-if="!sameDecimal(weightSum, '1')" class="size-4" />
      {{ t('settings.weightSum', { sum: fixed(weightSum, 4, lang) }) }}
    </p>

    <UiDialog v-model:visible="editing" :header="room ? t('settings.editRoom') : t('settings.addRoom')" width="sm">
      <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('settings.room') }}
          <input v-model="form.name" required maxlength="80" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('settings.area') }}
          <DecimalInput v-model="form.area_m2" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('settings.weightFraction') }}
          <DecimalInput v-model="form.cost_weight" :scale="4" :disabled="form.auto_weight_from_area" />
        </label>
        <label class="flex items-center gap-2 text-sm sm:col-span-2">
          <input v-model="form.auto_weight_from_area" type="checkbox" class="check">
          {{ t('settings.autoWeight') }}
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('settings.baseRent') }}
          <DecimalInput v-model="form.base_rent_monthly" />
        </label>
        <label class="flex items-center gap-2 self-end pb-2 text-sm">
          <input v-model="form.is_active" type="checkbox" class="check">
          {{ t('tariffs.active') }}
        </label>
        <div class="flex justify-end gap-2 sm:col-span-2">
          <UiButton variant="ghost" @click="editing = false">
            {{ t('common.cancel') }}
          </UiButton>
          <UiButton type="submit" :loading="busy">
            {{ t('common.save') }}
          </UiButton>
        </div>
      </form>
    </UiDialog>
  </section>
</template>
