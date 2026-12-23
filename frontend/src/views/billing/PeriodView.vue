<script setup lang="ts">
/**
 * One billing period: header (dates, reading date, rent), the utilities with their readings and
 * soft warnings, the shares. The owner or a manager edits a draft, recalculates, publishes and
 * reopens it. A family has the costs alone (stage 13): no shares, payment date or notification.
 */
import { ArrowLeft, FileText, Pencil, Plus, RotateCcw, Send, Trash2, TriangleAlert } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, call, type Schemas } from '@/api/client'
import PersonBadge from '@/components/PersonBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import { isLocale } from '@/i18n'
import { sum } from '@/lib/decimal'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, money, percent, quantity, unitLabel } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'
import EntryDialog from '@/views/billing/EntryDialog.vue'
import PeriodDialog from '@/views/billing/PeriodDialog.vue'
import SharePanel from '@/views/billing/SharePanel.vue'

type Entry = Schemas['EntryOut']

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const apartment = useApartmentStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))

const periodId = computed(() => Number(route.params.periodId))
const path = computed(() => ({ apartment_id: session.apartmentId!, period_id: periodId.value }))
const period = useLoad(() =>
  call(api.GET('/api/apartments/{apartment_id}/billing-periods/{period_id}/', { params: { path: path.value } })),
)
watch([path, () => session.profileVersion], period.reload, { immediate: true })

const p = computed(() => period.data.value)
const draft = computed(() => p.value?.status === 'DRAFT')
const owner = computed(() => session.canManage('BILLING'))
const editing = ref(false)
const entryDialog = ref(false)
const entry = ref<Entry | null>(null)
const shareId = ref<number | null>(null)
const share = computed(() => p.value?.shares.find((s) => s.id === shareId.value) ?? null)
const publishing = ref(false)
const publish = reactive({ due_date: '', notify: true })
const busy = ref(false)

function cost(e: Entry): string | null {
  return e.override_cost_gross ?? e.calculated_cost_gross
}

function warning(w: Schemas['WarningOut']): string {
  if (w.code === 'reading_gap') return t('billing.gapWarning', { value: quantity(w.expected, lang.value) })
  if (w.code === 'reading_missing') return t('billing.readingMissing')
  return t('billing.tariffWarning')
}

/** Metered utilities still without a reading: publishing asks about them (G7 of stage 6). */
const unread = computed(() =>
  (p.value?.entries ?? []).filter((e) => e.warnings.some((w) => w.code === 'reading_missing')).map((e) => e.utility_service_name),
)

/** Footer of the shares table: exact sums of the decimal strings. */
const totals = computed(() => {
  const shares = p.value?.shares ?? []
  return {
    media: sum(shares.map((s) => s.media_total)),
    grand: sum(shares.map((s) => s.grand_total)),
    remaining: sum(shares.map((s) => s.remaining_amount)),
  }
})

/** A participant may see the others' utilities, and their rents (the owner's choice, R1). */
const others = computed(() => (owner.value ? [] : (p.value?.other_shares ?? [])))
const othersRents = computed(() => others.value.some((s) => s.grand_total !== null))
const rentsShared = computed(() => apartment.current?.residents_see === 'SHARES_AND_RENTS')

function addEntry() {
  entry.value = null
  entryDialog.value = true
}

function editEntry(e: Entry) {
  entry.value = e
  entryDialog.value = true
}

async function run(action: () => Promise<unknown>, done?: string) {
  busy.value = true
  try {
    await action()
    if (done) feedback.done(done)
    await period.reload()
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

function deleteEntry(e: Entry) {
  confirm.require({
    message: t('billing.deleteEntry', { name: e.utility_service_name }),
    accept: () =>
      run(() =>
        call(
          api.DELETE('/api/apartments/{apartment_id}/billing-periods/{period_id}/entries/{entry_id}/', {
            params: { path: { ...path.value, entry_id: e.id } },
          }),
        ),
      ),
  })
}

const recalculate = () =>
  run(
    () => call(api.POST('/api/apartments/{apartment_id}/billing-periods/{period_id}/recalculate/', { params: { path: path.value } })),
    t('billing.recalculated'),
  )

async function confirmPublish() {
  publishing.value = false
  await run(
    () =>
      call(
        api.POST('/api/apartments/{apartment_id}/billing-periods/{period_id}/publish/', {
          params: { path: path.value },
          body: { due_date: publish.due_date || null, notify: publish.notify },
        }),
      ),
    t('billing.published'),
  )
}

function reopen() {
  confirm.require({
    message: t(session.isFamily ? 'billing.family.reopenConfirm' : 'billing.reopenConfirm'),
    accept: () =>
      run(() => call(api.POST('/api/apartments/{apartment_id}/billing-periods/{period_id}/reopen/', { params: { path: path.value } }))),
  })
}

function remove() {
  confirm.require({
    message: t('billing.deletePeriod'),
    accept: async () => {
      try {
        await call(api.DELETE('/api/apartments/{apartment_id}/billing-periods/{period_id}/', { params: { path: path.value } }))
        await router.replace({ name: 'billing', params: { apartmentId: session.apartmentId } })
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <RouterLink :to="{ name: 'billing', params: { apartmentId: session.apartmentId } }" class="inline-flex items-center gap-1 text-sm text-muted hover:text-ink">
      <ArrowLeft class="size-4" />
      {{ t('billing.periods') }}
    </RouterLink>

    <UiSkeleton v-if="period.loading.value && !p" height="12rem" />
    <p v-else-if="period.error.value" class="text-sm text-alert">
      {{ errorMessage(period.error.value) }}
    </p>

    <template v-if="p">
      <header class="card flex flex-col gap-3 p-5">
        <div class="flex flex-wrap items-center gap-3">
          <h1 class="text-xl font-semibold text-brand">
            {{ p.label }}
          </h1>
          <StatusTag :status="p.status" />
          <span class="num ml-auto text-xl font-semibold">{{ money(p.total_gross, lang) }}</span>
        </div>
        <dl class="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-muted">
              {{ t('billing.dates') }}
            </dt>
            <dd>{{ day(p.date_from) }} – {{ day(p.date_to) }}</dd>
          </div>
          <div>
            <dt class="text-muted">
              {{ t('billing.readingDate') }}
            </dt>
            <dd>{{ day(p.reading_date) }}</dd>
          </div>
          <div v-if="!session.isFamily">
            <dt class="text-muted">
              {{ t('billing.dueDate') }}
            </dt>
            <dd>{{ day(p.due_date) }}</dd>
          </div>
          <div>
            <dt class="text-muted">
              {{ t('billing.type') }}
            </dt>
            <dd>
              {{ t(`billing.periodType.${p.period_type}`) }}<template v-if="p.include_rent && !session.isFamily">
                · {{ t('billing.withRent') }}
              </template>
            </dd>
          </div>
        </dl>
        <p v-if="p.notes" class="text-sm whitespace-pre-line text-muted">
          {{ p.notes }}
        </p>
        <RouterLink
          v-if="!draft"
          :to="{ name: 'reports', params: { apartmentId: session.apartmentId }, query: { year: p.year, month: p.month } }"
          class="inline-flex items-center gap-1 self-start text-sm font-medium text-accent hover:text-brand"
        >
          <FileText class="size-4" aria-hidden="true" />
          {{ t('reports.monthReport') }}
        </RouterLink>
        <div v-if="owner" class="flex flex-wrap gap-2">
          <template v-if="draft">
            <UiButton variant="outline" size="sm" @click="editing = true">
              <Pencil class="size-4" />
              {{ t('common.edit') }}
            </UiButton>
            <UiButton variant="outline" size="sm" :loading="busy" @click="recalculate">
              <RotateCcw class="size-4" />
              {{ t('billing.recalculate') }}
            </UiButton>
            <UiButton size="sm" :disabled="!p.entries.length" @click="publishing = true">
              <Send class="size-4" />
              {{ t('billing.publish') }}
            </UiButton>
            <UiButton variant="danger" size="sm" @click="remove">
              <Trash2 class="size-4" />
              {{ t('common.delete') }}
            </UiButton>
          </template>
          <UiButton v-else variant="outline" size="sm" @click="reopen">
            <RotateCcw class="size-4" />
            {{ t('billing.reopen') }}
          </UiButton>
        </div>
      </header>

      <section class="card p-5">
        <div class="mb-3 flex items-center justify-between gap-2">
          <h2 class="font-semibold">
            {{ t('billing.utilities') }}
          </h2>
          <UiButton v-if="owner && draft" variant="ghost" size="sm" @click="addEntry">
            <Plus class="size-4" />
            {{ t('billing.addEntry') }}
          </UiButton>
        </div>
        <p v-if="owner && p.missing_utilities.length" class="mb-2 flex items-start gap-1 text-sm text-muted">
          <TriangleAlert class="size-4 shrink-0 text-warn" />
          {{ t('billing.missingUtilities', { names: p.missing_utilities.join(', ') }) }}
        </p>
        <p v-if="!p.entries.length" class="text-sm text-muted">
          {{ t('billing.noEntries') }}
        </p>
        <ul v-else class="divide-y divide-line">
          <li v-for="e in p.entries" :key="e.id" class="flex flex-wrap items-start gap-x-4 gap-y-1 py-3">
            <div class="min-w-40 flex-1">
              <p class="font-medium">
                {{ e.utility_service_name }}
              </p>
              <p v-for="r in e.readings" :key="r.id" class="num text-xs text-muted">
                {{ r.meter_name }}: {{ quantity(r.value_before, lang) }} → {{ quantity(r.value_after, lang) }}
              </p>
              <p v-for="w in e.warnings" :key="`${w.code}-${w.meter_id}`" class="mt-1 flex items-start gap-1 text-xs text-warn">
                <TriangleAlert class="size-4 shrink-0" />
                {{ warning(w) }}
              </p>
            </div>
            <div class="num text-right text-sm">
              <p class="font-semibold">
                {{ money(cost(e), lang) }}
              </p>
              <!-- what was measured or entered, not the 0 of a flat fee -->
              <p v-if="e.calculated_usage !== null && (e.readings.length || e.manual_quantity !== null)" class="text-xs text-muted">
                {{ quantity(e.calculated_usage, lang) }} {{ unitLabel(e.unit) }}
              </p>
              <p v-if="e.override_cost_gross !== null" class="text-xs text-muted">
                {{ t('billing.overridden') }}
              </p>
            </div>
            <div v-if="owner && draft" class="flex">
              <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="editEntry(e)">
                <Pencil class="size-4" />
              </UiButton>
              <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" @click="deleteEntry(e)">
                <Trash2 class="size-4" />
              </UiButton>
            </div>
          </li>
        </ul>
      </section>

      <section v-if="owner && !session.isFamily" class="card p-5">
        <h2 class="mb-3 font-semibold">
          {{ t('billing.shares') }}
        </h2>
        <p v-if="!p.shares.length" class="text-sm text-muted">
          {{ t('billing.noShares') }}
        </p>
        <div v-else class="overflow-x-auto">
          <!-- On a phone: who, the total, what is left and the state (days, weight and utilities
               in the share panel) -->
          <table class="num w-full text-sm sm:min-w-[40rem]">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="py-2 font-medium">
                  {{ t('billing.person') }}
                </th>
                <th class="hidden py-2 text-right font-medium sm:table-cell">
                  {{ t('billing.days') }}
                </th>
                <th class="hidden py-2 text-right font-medium sm:table-cell">
                  {{ t('billing.weight') }}
                </th>
                <th class="hidden py-2 text-right font-medium sm:table-cell">
                  {{ t('billing.media') }}
                </th>
                <th class="py-2 text-right font-medium">
                  {{ t('billing.total') }}
                </th>
                <th class="py-2 text-right font-medium">
                  {{ t('billing.remaining') }}
                </th>
                <th class="py-2" />
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr
                v-for="s in p.shares"
                :key="s.id"
                class="cursor-pointer hover:bg-canvas focus:bg-tint focus:outline-none"
                tabindex="0"
                @click="shareId = s.id"
                @keydown.enter="shareId = s.id"
              >
                <td class="py-2 font-medium">
                  <PersonBadge :name="s.display_name" :color="s.color_hex" />
                </td>
                <td class="hidden py-2 text-right sm:table-cell">
                  {{ s.days_present }}
                </td>
                <td class="hidden py-2 text-right sm:table-cell">
                  {{ percent(s.effective_weight_snapshot, lang) }}
                </td>
                <td class="hidden py-2 text-right whitespace-nowrap sm:table-cell">
                  {{ money(s.media_total, lang) }}
                </td>
                <td class="py-2 text-right font-semibold whitespace-nowrap">
                  {{ money(s.grand_total, lang) }}
                </td>
                <td class="py-2 text-right whitespace-nowrap">
                  {{ money(s.remaining_amount, lang) }}
                </td>
                <td class="py-2 pl-3 text-right">
                  <StatusTag :status="s.payment_status" />
                </td>
              </tr>
            </tbody>
            <!-- Column Media adds up to the period to the grosz (Largest Remainder); Razem also
                 holds rent and adjustments, so it can be more than the amount in the header -->
            <tfoot class="border-t-2 border-line font-semibold">
              <tr>
                <td class="py-2">
                  {{ t('billing.sum') }}
                </td>
                <td class="hidden sm:table-cell" />
                <td class="hidden sm:table-cell" />
                <td class="hidden py-2 text-right whitespace-nowrap sm:table-cell">
                  {{ money(totals.media, lang) }}
                </td>
                <td class="py-2 text-right whitespace-nowrap">
                  {{ money(totals.grand, lang) }}
                </td>
                <td class="py-2 text-right whitespace-nowrap">
                  {{ money(totals.remaining, lang) }}
                </td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      </section>

      <section v-else-if="p.shares[0]" class="card @container p-5">
        <p v-if="rentsShared" class="mb-3 rounded-lg bg-tint px-3 py-2 text-xs text-muted">
          {{ t('billing.rentsShared') }}
        </p>
        <SharePanel :share="p.shares[0]" :period="p" :apartment="apartment.current" :on-changed="period.reload" />
      </section>

      <section v-if="others.length" class="card p-5">
        <h2 class="mb-3 font-semibold">
          {{ t('billing.others') }}
        </h2>
        <div class="overflow-x-auto">
          <table class="num w-full text-sm">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="py-2 font-medium">
                  {{ t('billing.person') }}
                </th>
                <th class="hidden py-2 text-right font-medium sm:table-cell">
                  {{ t('billing.days') }}
                </th>
                <th class="hidden py-2 text-right font-medium sm:table-cell">
                  {{ t('billing.weight') }}
                </th>
                <th class="py-2 text-right font-medium">
                  {{ t('billing.media') }}
                </th>
                <template v-if="othersRents">
                  <th class="py-2 text-right font-medium">
                    {{ t('billing.total') }}
                  </th>
                  <th class="hidden py-2 text-right font-medium sm:table-cell">
                    {{ t('billing.remaining') }}
                  </th>
                  <th class="py-2" />
                </template>
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="s in others" :key="s.tenancy_id">
                <td class="py-2 font-medium">
                  <PersonBadge :name="s.display_name" :color="s.color_hex" />
                </td>
                <td class="hidden py-2 text-right sm:table-cell">
                  {{ s.days_present }}
                </td>
                <td class="hidden py-2 text-right sm:table-cell">
                  {{ percent(s.effective_weight_snapshot, lang) }}
                </td>
                <td class="py-2 text-right whitespace-nowrap">
                  {{ money(s.media_total, lang) }}
                </td>
                <template v-if="othersRents">
                  <td class="py-2 text-right font-semibold whitespace-nowrap">
                    {{ s.grand_total === null ? '—' : money(s.grand_total, lang) }}
                  </td>
                  <td class="hidden py-2 text-right whitespace-nowrap sm:table-cell">
                    {{ s.remaining_amount === null ? '—' : money(s.remaining_amount, lang) }}
                  </td>
                  <td class="py-2 pl-3 text-right">
                    <StatusTag v-if="s.payment_status" :status="s.payment_status" />
                  </td>
                </template>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <UiDialog
        :visible="share !== null"
        side
        :header="t('billing.share')"
        @update:visible="(open) => { if (!open) shareId = null }"
      >
        <SharePanel v-if="share" :share="share" :period="p" :apartment="apartment.current" :on-changed="period.reload" />
      </UiDialog>

      <UiDialog v-model:visible="publishing" :header="t('billing.publish')" width="sm">
        <form class="flex flex-col gap-4" @submit.prevent="confirmPublish">
          <p v-if="unread.length" class="flex items-start gap-1 rounded-lg bg-warn-tint p-3 text-sm">
            <TriangleAlert class="size-4 shrink-0 text-warn" />
            {{ t('billing.publishUnread', { names: unread.join(', ') }) }}
          </p>
          <p v-if="session.isFamily" class="text-sm">
            {{ t('billing.family.publishHint') }}
          </p>
          <template v-else>
            <label class="flex flex-col gap-1.5 text-sm font-medium">
              {{ t('billing.dueDate') }}
              <input v-model="publish.due_date" type="date" class="field">
              <span class="text-xs font-normal text-muted">{{ t('billing.dueDateHint') }}</span>
            </label>
            <label class="flex items-center gap-2 text-sm font-medium">
              <input v-model="publish.notify" type="checkbox" class="check">
              {{ t('billing.notifyTenants') }}
            </label>
          </template>
          <div class="flex justify-end gap-2">
            <UiButton variant="ghost" @click="publishing = false">
              {{ t('common.cancel') }}
            </UiButton>
            <UiButton type="submit">
              {{ t('billing.publish') }}
            </UiButton>
          </div>
        </form>
      </UiDialog>

      <PeriodDialog v-model:visible="editing" :period="p" @saved="period.reload" />
      <EntryDialog v-model:visible="entryDialog" :period="p" :entry="entry" @saved="period.reload" />
    </template>
  </section>
</template>
