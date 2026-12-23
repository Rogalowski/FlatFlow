<script setup lang="ts">
/**
 * Owner: the stays — never deleted; a stay ends (archive) or is handed over to the next person.
 * Invitation, "cut off access after settling", individual rent, the join equalization of the
 * shopping queue and the opt-outs of utilities. A family has only people (stage 13): no rooms,
 * rents, queue or opt-outs, and some of them without an account.
 */
import { Ellipsis, Plus } from '@lucide/vue'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import PersonBadge from '@/components/PersonBadge.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import { isLocale } from '@/i18n'
import { useConfirm } from '@/lib/confirm'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, money, today } from '@/lib/format'
import { addDays } from '@/lib/dates'
import { useLoad } from '@/lib/useLoad'
import { MODULES } from '@/navigation'
import { useSessionStore } from '@/stores/session'
import ExclusionsDialog from '@/views/settings/ExclusionsDialog.vue'
import type { TenancyMode as Mode } from '@/views/settings/tenancy'
import TenancyDialog from '@/views/settings/TenancyDialog.vue'

type Tenancy = Schemas['TenancyOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const path = computed(() => ({ apartment_id: session.apartmentId! }))

const data = useLoad(async () => {
  const [tenancies, rooms] = await Promise.all([
    call(api.GET('/api/apartments/{apartment_id}/tenancies/', { params: { path: path.value } })),
    call(api.GET('/api/apartments/{apartment_id}/rooms/', { params: { path: path.value } })),
  ])
  return { tenancies, rooms }
})
watch([() => session.apartmentId, () => session.profileVersion], data.reload, { immediate: true })

const groups = computed(() => {
  const all = data.data.value?.tenancies ?? []
  const ended = all.filter((x) => x.status === 'ARCHIVED').sort((a, b) => (b.end_date ?? '').localeCompare(a.end_date ?? ''))
  return [
    { label: t('settings.current'), list: all.filter((x) => x.status === 'ACTIVE') },
    { label: t('settings.scheduled'), list: all.filter((x) => x.status === 'SCHEDULED') },
    { label: t('settings.history'), list: ended },
  ]
})

/** What a co-manager edits, of the parts the apartment uses; empty for everybody else. */
function managed(x: Tenancy): string {
  const used = MODULES.filter((m) => session.uses(m.value))
  const parts = used.filter((m) => x.manages.includes(m.value))
  if (x.status === 'ARCHIVED' || !parts.length) return ''
  return t('settings.managesParts', {
    parts: parts.length === used.length ? t('settings.managesAll') : parts.map((m) => t(`modules.${m.value}`)).join(', '),
  })
}

/** How long the stay lasted (or lasts so far), counting its last day: whole months, or days
 *  under a month. */
function length(x: Tenancy): string {
  const end = addDays(x.end_date ?? today(), 1)
  if (x.status === 'SCHEDULED' || end <= x.start_date) return ''
  const [y1, m1, d1] = x.start_date.split('-').map(Number) as [number, number, number]
  const [y2, m2, d2] = end.split('-').map(Number) as [number, number, number]
  const months = (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0)
  if (months >= 1) return t('settings.months', months)
  return t('settings.days', Math.round((Date.parse(end) - Date.parse(x.start_date)) / 86_400_000))
}

/** Somebody to invite or to cut off: with an account, or with an address the owner typed in. */
function reachable(x: Tenancy): boolean {
  return x.has_account || x.invited
}

function fullName(x: Tenancy): string {
  return x.last_name ? `${x.display_name} ${x.last_name}` : x.display_name
}

const dialog = ref(false)
const mode = ref<Mode>('create')
const tenancy = ref<Tenancy | null>(null)
const exclusions = ref(false)

function open(m: Mode, x: Tenancy | null) {
  mode.value = m
  tenancy.value = x
  dialog.value = true
}

async function act(request: () => Promise<unknown>, done: string) {
  try {
    await request()
    feedback.done(done)
    await data.reload()
  } catch (error) {
    feedback.fail(error)
  }
}

function actionsFor(x: Tenancy): MenuItem[] {
  const tenancy_id = x.id
  const ids = { ...path.value, tenancy_id }
  const tenant = x.role === 'TENANT'
  const archivedStay = x.status === 'ARCHIVED'
  // Only what the backend allows for this stay (status and role), so nothing ends in 4xx
  const items: MenuItem[] = [{ label: t('settings.tenancyMode.edit'), command: () => open('edit', x) }]
  if (!archivedStay) {
    if (tenant && reachable(x) && !session.isDemo) {
      items.push({
        label: t('settings.invite'),
        command: () => act(() => call(api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/invite/', { params: { path: ids } })), t('settings.invited')),
      })
    }
    if (!session.isFamily) {
      if (session.uses('BILLING')) items.push({ label: t('settings.optOuts'), command: () => { tenancy.value = x; exclusions.value = true } })
      if (session.uses('EXPENSES') && x.status === 'ACTIVE') items.push({ label: t('settings.equalize'), command: () => equalize(x) })
      items.push({ label: t('settings.tenancyMode.replace'), command: () => open('replace', x) })
    }
    items.push({ label: t('settings.tenancyMode.archive'), command: () => open('archive', x) })
    // A stay that has not started changes its dates instead (H8 of stage 10)
    if (x.status === 'ACTIVE') items.push({ label: t('settings.tenancyMode.remove'), command: () => open('remove', x) })
  } else if (tenant && reachable(x)) {
    items.push({
      label: x.access_revoked ? t('settings.restoreAccess') : t('settings.revokeAccess'),
      command: () => revoke(x),
    })
  }
  return items
}

function equalize(x: Tenancy) {
  confirm.require({
    message: t('settings.equalizeConfirm', { name: x.display_name }),
    accept: () =>
      act(
        () =>
          call(
            api.POST('/api/apartments/{apartment_id}/expenses/equalize-join/', {
              params: { path: path.value },
              body: { user_id: x.user_id, billing_year: Number(today().slice(0, 4)) },
            }),
          ),
        t('settings.equalized'),
      ),
  })
}

function revoke(x: Tenancy) {
  const revoked = !x.access_revoked
  confirm.require({
    message: revoked ? t('settings.revokeConfirm', { name: x.display_name }) : t('settings.restoreConfirm', { name: x.display_name }),
    accept: () =>
      act(
        () =>
          call(
            api.POST('/api/apartments/{apartment_id}/tenancies/{tenancy_id}/revoke-access/', {
              params: { path: { ...path.value, tenancy_id: x.id } },
              body: { revoked },
            }),
          ),
        t('common.saved'),
      ),
  })
}
</script>

<template>
  <section class="card p-5">
    <div class="mb-3 flex items-center justify-between gap-2">
      <h2 class="font-semibold">
        {{ t(session.isFamily ? 'settings.household' : 'settings.tenants') }}
      </h2>
      <!-- The dialog needs the rooms: a click before they load would open it empty -->
      <UiButton variant="ghost" size="sm" :disabled="!data.data.value" @click="open('create', null)">
        <Plus class="size-4" />
        {{ t(session.isFamily ? 'settings.addMember' : 'settings.tenancyMode.create') }}
      </UiButton>
    </div>
    <p v-if="data.error.value" class="text-sm text-alert">
      {{ errorMessage(data.error.value) }}
    </p>

    <div v-for="{ label, list } in groups" :key="label" class="mb-4">
      <h3 v-if="list.length" class="mb-1 text-sm font-semibold text-muted">
        {{ label }}
      </h3>
      <ul class="divide-y divide-line">
        <li v-for="x in list" :key="x.id" class="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5 text-sm">
          <div class="min-w-48 flex-1">
            <p class="flex flex-wrap items-center gap-1.5 font-medium">
              <PersonBadge :name="fullName(x)" :color="x.color_hex" />
              <span v-if="x.role === 'OWNER_RESIDENT'" class="text-xs text-muted">{{ t(session.isRental ? 'shell.owner' : 'shell.lead') }}</span>
              <span v-if="managed(x)" class="rounded-full bg-tint px-2 py-0.5 text-xs text-accent">{{ managed(x) }}</span>
              <span v-if="x.invited && x.status !== 'ARCHIVED'" class="rounded-full bg-warn-tint px-2 py-0.5 text-xs text-warn">{{ t('settings.notJoined') }}</span>
              <span v-else-if="!x.has_account && !x.account_removed" class="rounded-full bg-canvas px-2 py-0.5 text-xs text-muted">{{ t('settings.noAccount') }}</span>
              <span v-if="x.account_removed" class="rounded-full bg-canvas px-2 py-0.5 text-xs text-muted">{{ t('settings.accountRemoved') }}</span>
            </p>
            <p class="text-xs text-muted">
              <template v-if="!session.isFamily">
                {{ x.room_name }} ·
              </template>{{ day(x.start_date) }} – {{ x.end_date ? day(x.end_date) : '…' }}<template v-if="length(x)">
                · {{ length(x) }}
              </template>
            </p>
            <p v-if="x.phone || x.email" class="flex flex-wrap gap-x-3 text-xs">
              <a v-if="x.phone" :href="`tel:${x.phone}`" class="text-accent hover:underline">{{ x.phone }}</a>
              <a v-if="x.email" :href="`mailto:${x.email}`" class="text-accent hover:underline">{{ x.email }}</a>
            </p>
          </div>
          <span v-if="x.monthly_rent && !session.isFamily" class="num">{{ t('settings.rentValue', { amount: money(x.monthly_rent, lang) }) }}</span>
          <span v-if="x.access_revoked" class="rounded-full bg-alert-tint px-2 py-0.5 text-xs font-semibold text-alert">{{ t('settings.accessRevoked') }}</span>
          <UiMenu :items="actionsFor(x)">
            <template #trigger="{ toggle, open: isOpen }">
              <UiButton variant="ghost" size="sm" icon :aria-label="t('settings.actions')" aria-haspopup="menu" :aria-expanded="isOpen" @click="toggle">
                <Ellipsis class="size-4" />
              </UiButton>
            </template>
          </UiMenu>
        </li>
      </ul>
    </div>

    <TenancyDialog v-if="data.data.value" v-model:visible="dialog" :mode="mode" :tenancy="tenancy" :rooms="data.data.value.rooms" @saved="data.reload" />
    <ExclusionsDialog v-model:visible="exclusions" :tenancy="tenancy" />
  </section>
</template>
