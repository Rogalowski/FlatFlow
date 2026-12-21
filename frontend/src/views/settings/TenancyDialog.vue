<script setup lang="ts">
/**
 * Owner: a stay — a new one (with an invitation), the dates and individual rent of one, its end
 * (archive) or a handover to the next person from the following day.
 */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import DecimalInput from '@/components/DecimalInput.vue'
import { isLocale } from '@/i18n'
import { addDays } from '@/lib/dates'
import { useFeedback } from '@/lib/feedback'
import { money, today } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import type { TenancyMode } from '@/views/settings/tenancy'

type Mode = TenancyMode
type Tenancy = Schemas['TenancyOut']

const props = defineProps<{ mode: Mode; tenancy: Tenancy | null; rooms: Schemas['RoomOut'][] }>()
const emit = defineEmits<{ saved: [] }>()
const visible = defineModel<boolean>('visible', { required: true })

const { t, locale } = useI18n()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const session = useSessionStore()
const feedback = useFeedback()
const busy = ref(false)
const languages = computed(() => [
  { value: 'pl', label: t('language.name.pl') },
  { value: 'en', label: t('language.name.en') },
])
const form = reactive({
  room_id: null as number | null,
  email: '',
  display_name: '',
  preferred_language: 'pl' as 'pl' | 'en',
  start_date: today(),
  end_date: '',
  monthly_rent: '',
  send_invite: true,
})

watch(visible, (open) => {
  if (!open) return
  const x = props.tenancy
  Object.assign(form, {
    room_id: x?.room_id ?? props.rooms.find((r) => r.is_active)?.id ?? null,
    email: props.mode === 'edit' ? (x?.email ?? '') : '',
    display_name: props.mode === 'edit' ? (x?.display_name ?? '') : '',
    preferred_language: 'pl',
    start_date: props.mode === 'edit' ? (x?.start_date ?? today()) : today(),
    end_date: props.mode === 'edit' ? (x?.end_date ?? '') : props.mode === 'create' ? '' : today(),
    // A new person starts with the room's base rent unless an own rent is typed in
    monthly_rent: props.mode === 'edit' ? (x?.monthly_rent ?? '') : '',
    send_invite: true,
  })
})

watch(
  () => form.end_date,
  (end) => {
    if (props.mode === 'replace' && end) form.start_date = addDays(end, 1)
  },
)

const header = computed(() => t(`settings.tenancyMode.${props.mode}`))
const room = computed(() => props.rooms.find((r) => r.id === (props.mode === 'create' ? form.room_id : props.tenancy?.room_id)))
/** Empty rent: the room's base rent for a new stay (field omitted), none when editing (null). */
const rentHint = computed(() =>
  props.mode === 'edit'
    ? t('settings.noRent')
    : t('settings.rentFromRoom', { amount: room.value?.base_rent_monthly ? money(room.value.base_rent_monthly, lang.value) : t('settings.noRent') }),
)

async function save() {
  const apartment_id = session.apartmentId!
  const person = {
    email: form.email.trim(),
    display_name: form.display_name.trim(),
    preferred_language: form.preferred_language,
    send_invite: form.send_invite,
    // omitted = the room's base rent (backend); null would mean "no rent"
    ...(form.monthly_rent ? { monthly_rent: form.monthly_rent } : {}),
  }
  busy.value = true
  try {
    const tenancy_id = props.tenancy?.id ?? 0
    if (props.mode === 'create') {
      await call(
        api.POST('/api/apartments/{apartment_id}/tenancies/', {
          params: { path: { apartment_id } },
          body: { ...person, room_id: form.room_id!, start_date: form.start_date, end_date: form.end_date || null },
        }),
      )
    } else if (props.mode === 'edit') {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/', {
          params: { path: { apartment_id, tenancy_id } },
          body: { start_date: form.start_date, end_date: form.end_date || null, monthly_rent: form.monthly_rent || null },
        }),
      )
    } else if (props.mode === 'archive') {
      await call(
        api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/archive/', {
          params: { path: { apartment_id, tenancy_id } },
          body: { end_date: form.end_date },
        }),
      )
    } else {
      await call(
        api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/replace/', {
          params: { path: { apartment_id, tenancy_id } },
          body: { ...person, end_date: form.end_date, start_date: form.start_date },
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
  <UiDialog v-model:visible="visible" :header="header" width="md">
    <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
      <p v-if="tenancy && mode !== 'edit'" class="text-sm text-muted sm:col-span-2">
        {{ t('settings.stayOf', { name: tenancy.display_name, room: tenancy.room_name }) }}
      </p>
      <label v-if="mode === 'create'" class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('settings.room') }}
        <UiSelect v-model="form.room_id" :options="rooms.filter((r) => r.is_active).map((o) => ({ value: o.id, label: o.name }))" required />
      </label>
      <label v-if="mode === 'archive' || mode === 'replace' || mode === 'edit'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ mode === 'edit' ? t('settings.end') : t('settings.lastDay') }}
        <input v-model="form.end_date" type="date" :required="mode !== 'edit'" class="field">
      </label>
      <template v-if="mode === 'create' || mode === 'replace'">
        <label class="flex flex-col gap-1.5 text-sm font-medium" :class="mode === 'create' ? 'sm:col-span-2' : ''">
          {{ mode === 'replace' ? t('settings.newPersonFrom') : t('settings.start') }}
          <input v-model="form.start_date" type="date" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.displayName') }}
          <input v-model="form.display_name" required maxlength="80" class="field" autofocus>
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.email') }}
          <input v-model="form.email" type="email" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('language.label') }}
          <UiSelect v-model="form.preferred_language" :options="languages" />
        </label>
      </template>
      <label v-if="mode === 'edit'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.start') }}
        <input v-model="form.start_date" type="date" required class="field">
      </label>
      <label v-if="mode !== 'archive'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.rent') }}
        <DecimalInput v-model="form.monthly_rent" :placeholder="rentHint" />
      </label>
      <label v-if="mode === 'create' || mode === 'replace'" class="flex items-center gap-2 text-sm sm:col-span-2">
        <input v-model="form.send_invite" type="checkbox" class="check">
        {{ t('settings.sendInvite') }}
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
