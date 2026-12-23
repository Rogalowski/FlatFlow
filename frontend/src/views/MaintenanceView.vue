<script setup lang="ts">
/** Maintenance items (water filter, boiler, sensors…) with the time to the next due date. */
import { ExternalLink, Pencil, Plus, Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import AuditPanel from '@/components/AuditPanel.vue'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import StatusTag from '@/components/StatusTag.vue'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, today } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

type Item = Schemas['ItemOut']

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()

const items = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/maintenance/', { params: { path: { apartment_id: session.apartmentId! } } })),
)
watch(() => session.apartmentId, items.reload, { immediate: true })
/** The history panels read again after every change of the list. */
const reloads = ref(0)
watch(() => items.data.value, () => (reloads.value += 1))

/** How much of the interval has passed (0..1); overdue items are full. */
function elapsed(item: Item): number {
  if (!item.interval_days || item.days_left === null) return 0
  return Math.min(1, Math.max(0, (item.interval_days - item.days_left) / item.interval_days))
}

const BAR: Record<string, string> = { OVERDUE: 'bg-alert', DUE_SOON: 'bg-warn', OK: 'bg-ok' }

/** "Done today" asks first (G2 of stage 6); one request at a time. */
const marking = ref<number | null>(null)

function done(item: Item) {
  confirm.require({
    message: t('maintenance.doneConfirm', { name: item.name, date: day(today()) }),
    accept: async () => {
      if (marking.value !== null) return
      marking.value = item.id
      try {
        await call(
          api.POST('/api/apartments/{apartment_id}/maintenance/{item_id}/mark-done/', {
            params: { path: { apartment_id: session.apartmentId!, item_id: item.id } },
            body: {}, // the server's today (Europe/Warsaw), not the browser's
          }),
        )
        feedback.done(t('maintenance.marked', { name: item.name }))
        await items.reload()
      } catch (error) {
        feedback.fail(error)
      } finally {
        marking.value = null
      }
    },
  })
}

const editing = ref(false)
const item = ref<Item | null>(null)
const busy = ref(false)
const form = reactive({ name: '', last_done_date: '', interval_days: null as number | null, vendor_info: '', purchase_url: '', notify_email_enabled: true })

function edit(i: Item | null) {
  item.value = i
  Object.assign(form, {
    name: i?.name ?? '',
    last_done_date: i?.last_done_date ?? '',
    interval_days: i?.interval_days ?? null,
    vendor_info: i?.vendor_info ?? '',
    purchase_url: i?.purchase_url ?? '',
    notify_email_enabled: i?.notify_email_enabled ?? true,
  })
  editing.value = true
}

async function save() {
  const fields = {
    name: form.name.trim(),
    last_done_date: form.last_done_date || null,
    interval_days: form.interval_days,
    vendor_info: form.vendor_info.trim(),
    purchase_url: form.purchase_url.trim() || null,
    notify_email_enabled: form.notify_email_enabled,
  }
  const apartment_id = session.apartmentId!
  busy.value = true
  try {
    if (item.value) {
      await call(api.PATCH('/api/apartments/{apartment_id}/maintenance/{item_id}/', { params: { path: { apartment_id, item_id: item.value.id } }, body: fields }))
    } else {
      await call(api.POST('/api/apartments/{apartment_id}/maintenance/', { params: { path: { apartment_id } }, body: fields }))
    }
    editing.value = false
    await items.reload()
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

function remove(i: Item) {
  confirm.require({
    message: t('maintenance.deleteConfirm', { name: i.name }),
    accept: async () => {
      try {
        await call(api.DELETE('/api/apartments/{apartment_id}/maintenance/{item_id}/', { params: { path: { apartment_id: session.apartmentId!, item_id: i.id } } }))
        await items.reload()
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('maintenance.title')" :description="t('pages.maintenance')" photo="laundry">
      <template v-if="session.canManage('MAINTENANCE')" #default>
        <UiButton @click="edit(null)">
          <Plus class="size-4" />
          {{ t('maintenance.add') }}
        </UiButton>
      </template>
    </PageHeader>

    <UiSkeleton v-if="items.loading.value && !items.data.value" height="10rem" />
    <p v-else-if="items.error.value" class="text-sm text-alert">
      {{ errorMessage(items.error.value) }}
    </p>
    <div v-else-if="!items.data.value?.length" class="card">
      <EmptyState :title="t('maintenance.empty')" />
    </div>

    <div class="grid gap-4 md:grid-cols-2">
      <article v-for="i in items.data.value ?? []" :key="i.id" class="card flex flex-col gap-3 p-5">
        <div class="flex items-start gap-2">
          <h2 class="mr-auto font-semibold">
            {{ i.name }}
          </h2>
          <StatusTag :status="i.state" />
        </div>
        <div v-if="i.interval_days">
          <div class="h-2 overflow-hidden rounded-full bg-line">
            <div class="h-full rounded-full" :class="BAR[i.state] ?? 'bg-accent'" :style="{ width: `${elapsed(i) * 100}%` }" />
          </div>
        </div>
        <!-- One line where the card is wide enough -->
        <p class="flex flex-wrap justify-between gap-x-4 text-sm text-muted">
          <span v-if="i.interval_days">
            {{ t('maintenance.next', { date: day(i.next_due_date) }) }} ·
            {{ (i.days_left ?? 0) >= 0 ? t('maintenance.daysLeft', i.days_left ?? 0) : t('maintenance.daysLate', -(i.days_left ?? 0)) }}
          </span>
          <span>
            {{ t('maintenance.lastDone', { date: day(i.last_done_date) }) }}<template v-if="i.interval_days">
              · {{ t('maintenance.every', i.interval_days) }}
            </template>
          </span>
        </p>
        <p v-if="i.vendor_info" class="text-sm whitespace-pre-line">
          {{ i.vendor_info }}
        </p>
        <a v-if="i.purchase_url" :href="i.purchase_url" target="_blank" rel="noopener noreferrer" class="inline-flex items-center gap-1 text-sm font-medium text-accent hover:underline">
          <ExternalLink class="size-4" />
          {{ t('maintenance.buy') }}
        </a>
        <div class="mt-auto flex flex-wrap items-center gap-2 pt-1">
          <UiButton size="sm" :loading="marking === i.id" :disabled="marking !== null" @click="done(i)">
            {{ t('maintenance.doneToday') }}
          </UiButton>
          <template v-if="session.canManage('MAINTENANCE')">
            <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" class="ml-auto" @click="edit(i)">
              <Pencil class="size-4" />
            </UiButton>
            <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="remove(i)">
              <Trash2 class="size-4" />
            </UiButton>
          </template>
        </div>
        <AuditPanel module="MAINTENANCE" :object-id="i.id" action="DONE" :title="t('maintenance.doneHistory')" :version="reloads" plain />
      </article>
    </div>

    <AuditPanel module="MAINTENANCE" :version="reloads" />

    <UiDialog v-model:visible="editing" :header="item ? t('maintenance.edit') : t('maintenance.add')" width="md">
      <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('maintenance.name') }}
          <input v-model="form.name" required maxlength="120" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('maintenance.lastDoneLabel') }}
          <input v-model="form.last_done_date" type="date" :max="today()" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('maintenance.interval') }}
          <UiNumber v-model="form.interval_days" :min="1" :max="3650" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('maintenance.vendor') }}
          <textarea v-model="form.vendor_info" rows="2" class="field" />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('maintenance.url') }}
          <input v-model="form.purchase_url" type="url" class="field">
        </label>
        <label class="flex items-center gap-2 text-sm sm:col-span-2">
          <input v-model="form.notify_email_enabled" type="checkbox" class="check">
          {{ t('maintenance.email') }}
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
