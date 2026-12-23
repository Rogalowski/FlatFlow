<script setup lang="ts">
/**
 * Owner: a stay — a new one (with an invitation), the dates and individual rent of one, its end
 * (archive) or a handover to the next person from the following day. What it asks for depends on
 * the kind of the apartment (stage 13): a last name and a phone only of a tenant of a rental, an
 * e-mail address of everybody but a family member (a child may have none).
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
import { MODULES } from '@/navigation'
import { useSessionStore, type Module } from '@/stores/session'
import ManagerFields from '@/views/settings/ManagerFields.vue'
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
  last_name: '',
  phone: '',
  preferred_language: 'pl' as 'pl' | 'en',
  start_date: today(),
  end_date: '',
  monthly_rent: '',
  send_invite: true,
  revoke_access: true,
  manages: [] as Module[],
})

/** What the person edits today, of the parts the apartment uses. */
function managedNow(): Module[] {
  return props.mode === 'edit' ? (props.tenancy?.manages ?? []).filter(session.uses) : []
}

watch(visible, (open) => {
  if (!open) return
  const x = props.tenancy
  Object.assign(form, {
    room_id: x?.room_id ?? props.rooms.find((r) => r.is_active)?.id ?? null,
    email: props.mode === 'edit' ? (x?.email ?? '') : '',
    display_name: props.mode === 'edit' ? (x?.display_name ?? '') : '',
    last_name: props.mode === 'edit' ? (x?.last_name ?? '') : '',
    phone: props.mode === 'edit' ? (x?.phone ?? '') : '',
    preferred_language: 'pl',
    // A family from 1 January, as its first person: earlier bills of the year can be typed in
    start_date: props.mode === 'edit' ? (x?.start_date ?? today()) : session.isFamily ? `${today().slice(0, 4)}-01-01` : today(),
    end_date: props.mode === 'edit' ? (x?.end_date ?? '') : props.mode === 'create' ? '' : today(),
    // A new person starts with the room's base rent unless an own rent is typed in
    monthly_rent: props.mode === 'edit' ? (x?.monthly_rent ?? '') : '',
    send_invite: true,
    revoke_access: true,
    manages: managedNow(),
  })
})

watch(
  () => form.end_date,
  (end) => {
    if (props.mode === 'replace' && end) form.start_date = addDays(end, 1)
  },
)

const header = computed(() =>
  session.isFamily && props.mode === 'create' ? t('settings.addMember') : t(`settings.tenancyMode.${props.mode}`),
)
const adding = computed(() => props.mode === 'create' || props.mode === 'replace')
/** The owner's own stay only ends: nobody cuts the owner off. */
const ownStay = computed(() => props.tenancy?.user_id === session.me?.id)
/** The new person is the owner: no last name or phone needed, no role to give. */
const addsSelf = computed(() => form.email.trim().toLowerCase() === session.me?.email)
const needsContact = computed(() => session.isRental && !addsSelf.value)
/** A person without an account (a child in a family, or somebody who has not accepted the
 *  invitation yet): the owner corrects what he typed in; a new address invites them. */
const nameless = computed(() => props.mode === 'edit' && !!props.tenancy && !props.tenancy.has_account && !props.tenancy.account_removed)
/** Somebody who logs in, outside a rental, may help to run the home. */
const canHelp = computed(() => {
  if (session.isRental) return false
  if (props.mode === 'create') return form.email.trim() !== '' && !addsSelf.value
  if (props.mode !== 'edit' || ownStay.value || props.tenancy?.status === 'ARCHIVED') return false
  return !nameless.value || form.email.trim() !== ''
})
/** Only somebody else with an account, or a link to join with, has an access to cut off. */
const cutsOff = computed(() => props.mode === 'remove' && !ownStay.value && !!(props.tenancy?.has_account || props.tenancy?.invited))
/** Edit: the private fields the owner may write, only the empty ones of somebody with an account. */
const writable = computed(() => ({
  last_name: nameless.value || !props.tenancy?.last_name,
  phone: nameless.value || !props.tenancy?.phone,
}))
/** What the owner typed in a field of the person, unless it is empty or as it was. */
function changed(field: 'display_name' | 'email' | 'last_name' | 'phone') {
  const value = form[field].trim()
  return value && value !== props.tenancy?.[field] ? { [field]: value } : {}
}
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
    email: form.email.trim() || null,
    display_name: form.display_name.trim(),
    last_name: form.last_name.trim() || null,
    phone: form.phone.trim() || null,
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
          body: { ...person, room_id: form.room_id!, start_date: form.start_date, end_date: form.end_date || null, manages: canHelp.value ? form.manages : [] },
        }),
      )
    } else if (props.mode === 'edit') {
      // The owner fills an empty last name or phone of the person, never changes one (K9)
      const profile = {
        ...(writable.value.last_name ? changed('last_name') : {}),
        ...(writable.value.phone ? changed('phone') : {}),
        ...(nameless.value ? { ...changed('display_name'), ...changed('email') } : {}),
        // Only when changed. A part switched off in the apartment is not shown here: it stays when
        // nothing changed, and is taken away with a new choice (no role the owner does not see)
        ...(canHelp.value && MODULES.some((m) => form.manages.includes(m.value) !== managedNow().includes(m.value)) ? { manages: form.manages } : {}),
      }
      await call(
        api.PATCH('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/', {
          params: { path: { apartment_id, tenancy_id } },
          body: {
            start_date: form.start_date,
            end_date: form.end_date || null,
            // Hidden in a family: a rent from before stays as it was
            ...(session.isFamily ? {} : { monthly_rent: form.monthly_rent || null }),
            ...profile,
          },
        }),
      )
    } else if (props.mode === 'archive') {
      await call(
        api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/archive/', {
          params: { path: { apartment_id, tenancy_id } },
          body: { end_date: form.end_date },
        }),
      )
    } else if (props.mode === 'remove') {
      await call(
        api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/remove/', {
          params: { path: { apartment_id, tenancy_id } },
          body: { end_date: form.end_date, revoke_access: cutsOff.value && form.revoke_access },
        }),
      )
      feedback.done(t('settings.removed'))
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
        {{ session.isFamily ? tenancy.display_name : t('settings.stayOf', { name: tenancy.display_name, room: tenancy.room_name }) }}
      </p>
      <p v-if="mode === 'remove'" class="rounded-lg bg-warn-tint px-3 py-2 text-sm sm:col-span-2">
        {{ t('settings.removeHint') }}
      </p>
      <label v-if="mode === 'create' && !session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('settings.room') }}
        <UiSelect v-model="form.room_id" :options="rooms.filter((r) => r.is_active).map((o) => ({ value: o.id, label: o.name }))" required />
      </label>
      <label v-if="mode === 'edit'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.start') }}
        <input v-model="form.start_date" type="date" required class="field">
      </label>
      <label v-if="mode === 'archive' || mode === 'replace' || mode === 'edit' || mode === 'remove'" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ mode === 'edit' ? t('settings.end') : t('settings.lastDay') }}
        <input v-model="form.end_date" type="date" :required="mode !== 'edit'" :max="mode === 'remove' && form.revoke_access && cutsOff ? today() : undefined" class="field">
      </label>
      <label v-if="cutsOff" class="flex items-center gap-2 self-end pb-2 text-sm">
        <input v-model="form.revoke_access" type="checkbox" class="check">
        {{ t('settings.revokeOnRemove') }}
      </label>
      <template v-if="adding">
        <label class="flex flex-col gap-1.5 text-sm font-medium" :class="mode === 'create' ? 'sm:col-span-2' : ''">
          {{ mode === 'replace' ? t('settings.newPersonFrom') : t('settings.start') }}
          <input v-model="form.start_date" type="date" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.displayName') }}
          <input v-model="form.display_name" required maxlength="80" class="field" autofocus>
        </label>
        <label v-if="session.isRental" class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.lastName') }}
          <input v-model="form.last_name" :required="needsContact" maxlength="100" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          <span>{{ t('auth.email') }} <span v-if="session.isFamily" class="font-normal text-muted">({{ t('common.optional') }})</span></span>
          <input v-model="form.email" type="email" :required="!session.isFamily" class="field">
        </label>
        <p v-if="session.isFamily" class="-mt-2 text-xs text-muted sm:col-span-2">
          {{ t('settings.emailHint') }}
        </p>
        <label v-if="session.isRental" class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.phone') }}
          <input v-model="form.phone" type="tel" :required="needsContact" maxlength="30" :placeholder="t('auth.phoneHint')" class="field">
        </label>
        <label v-if="form.email.trim() || !session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('language.label') }}
          <UiSelect v-model="form.preferred_language" :options="languages" />
        </label>
      </template>
      <template v-if="nameless">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.displayName') }}
          <input v-model="form.display_name" required maxlength="80" class="field">
        </label>
        <template v-if="tenancy?.status !== 'ARCHIVED'">
          <label class="flex flex-col gap-1.5 text-sm font-medium">
            <span>{{ t('auth.email') }} <span v-if="!tenancy?.invited" class="font-normal text-muted">({{ t('common.optional') }})</span></span>
            <input v-model="form.email" type="email" :required="tenancy?.invited" class="field">
          </label>
          <p class="-mt-2 text-xs text-muted sm:col-span-2">
            {{ t(tenancy?.invited ? 'settings.emailWaiting' : 'settings.emailLater') }}
          </p>
        </template>
      </template>
      <template v-if="mode === 'edit' && !session.isFamily">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.lastName') }}
          <input v-model="form.last_name" maxlength="100" class="field" :disabled="!writable.last_name">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.phone') }}
          <input v-model="form.phone" type="tel" maxlength="30" :placeholder="t('auth.phoneHint')" class="field" :disabled="!writable.phone">
        </label>
      </template>
      <label v-if="(adding || mode === 'edit') && !session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.rent') }}
        <DecimalInput v-model="form.monthly_rent" :placeholder="rentHint" />
      </label>
      <ManagerFields v-if="canHelp" v-model="form.manages" class="sm:col-span-2" />
      <p v-if="session.isDemo && form.email.trim() && !addsSelf && (adding || nameless)" class="text-sm text-muted sm:col-span-2">
        {{ t('demo.email') }}
      </p>
      <div v-else-if="adding && form.email.trim() && !addsSelf" class="text-sm sm:col-span-2">
        <label class="flex items-center gap-2">
          <input v-model="form.send_invite" type="checkbox" class="check">
          {{ t('settings.sendInvite') }}
        </label>
        <p class="mt-1 text-xs text-muted">
          {{ t('settings.inviteHint') }}
        </p>
      </div>
      <div class="flex justify-end gap-2 sm:col-span-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :variant="mode === 'remove' ? 'danger' : 'primary'">
          {{ mode === 'remove' ? t('settings.tenancyMode.remove') : t('common.save') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
