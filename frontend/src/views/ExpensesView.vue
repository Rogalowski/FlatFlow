<script setup lang="ts">
/**
 * Shared shopping, a list separate from the utilities: the year's purchases, each resident's
 * running total with the queue (the lowest total buys next) and, for the owner, closing the year.
 * A family (stage 13) has no queue: the purchases and who spent how much.
 */
import { Pencil, Plus, Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import AuditPanel from '@/components/AuditPanel.vue'
import DecimalInput from '@/components/DecimalInput.vue'
import PageHeader from '@/components/PageHeader.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import { isLocale } from '@/i18n'
import { compare, progress } from '@/lib/decimal'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, money, today } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

type Expense = Schemas['ExpenseOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const thisYear = Number(today().slice(0, 4))
const year = ref(thisYear)
const years = computed(() => [thisYear + 1, thisYear, thisYear - 1, thisYear - 2].map((y) => ({ value: y, label: String(y) })))

const data = useLoad(async () => {
  const params = { path: { apartment_id: session.apartmentId! }, query: { year: year.value } }
  const [summary, expenses] = await Promise.all([
    call(api.GET('/api/apartments/{apartment_id}/expenses/summary/', { params })),
    call(api.GET('/api/apartments/{apartment_id}/expenses/', { params })),
  ])
  return { summary, expenses }
})
watch([() => session.apartmentId, year, () => session.profileVersion], data.reload, { immediate: true })
/** The history panel reads again after every change of the list (new, edited, deleted). */
const reloads = ref(0)
watch(() => data.data.value, () => (reloads.value += 1))

const residents = computed(() => data.data.value?.summary.residents ?? [])
/** In a family only who bought something: a small child has no bar. */
const spenders = computed(() => (session.isFamily ? residents.value.filter((r) => compare(r.total, '0') !== 0) : residents.value))
/** The differences are in the next year already. A year can be closed only once it is over. */
const closed = computed(() => data.data.value?.summary.closed ?? false)
const canClose = computed(() => year.value < thisYear && !closed.value && session.canManage('EXPENSES'))
/** From December until the server closes the year on 6 January (`CLOSING_DAY`): what is coming. */
const closesItself = computed(() => {
  if (closed.value || residents.value.length < 2 || !data.data.value?.expenses.length) return false
  return year.value === thisYear ? today().slice(5, 7) === '12' : year.value === thisYear - 1 && today().slice(5) < '01-06'
})
const highest = computed(() => residents.value.reduce((top, r) => (compare(r.total, top) > 0 ? r.total : top), '0'))

const ENTRY_TYPES = ['PURCHASE', 'ADJUSTMENT'] as const
const editing = ref(false)
const expense = ref<Expense | null>(null)
const form = reactive({
  expense_date: today(),
  amount: '',
  description: '',
  paid_by_id: null as number | null,
  entry_type: 'PURCHASE' as (typeof ENTRY_TYPES)[number],
})
const entryTypes = computed(() => ENTRY_TYPES.map((value) => ({ value, label: t(`expenses.type.${value}`) })))
const busy = ref(false)

function canChange(e: Expense): boolean {
  // As the backend: a participant changes the purchases he entered himself
  return session.canManage('EXPENSES') || (e.created_by_id === session.me?.id && e.entry_type === 'PURCHASE')
}

function edit(e: Expense | null) {
  expense.value = e
  Object.assign(form, {
    expense_date: e?.expense_date ?? today(),
    amount: e?.amount ?? '',
    description: e?.description ?? '',
    paid_by_id: e?.paid_by_id ?? session.me?.id ?? null,
    entry_type: e?.entry_type === 'ADJUSTMENT' ? 'ADJUSTMENT' : 'PURCHASE',
  })
  editing.value = true
}

async function save() {
  const apartment_id = session.apartmentId!
  const fields = {
    expense_date: form.expense_date,
    amount: form.amount,
    description: form.description.trim(),
    ...(session.canManage('EXPENSES') && form.paid_by_id ? { paid_by_id: form.paid_by_id } : {}),
  }
  busy.value = true
  try {
    if (expense.value) {
      await call(
        api.PATCH('/api/apartments/{apartment_id}/expenses/{expense_id}/', {
          params: { path: { apartment_id, expense_id: expense.value.id } },
          body: fields,
        }),
      )
    } else {
      await call(
        api.POST('/api/apartments/{apartment_id}/expenses/', {
          params: { path: { apartment_id } },
          body: { ...fields, ...(session.canManage('EXPENSES') ? { entry_type: form.entry_type } : {}) },
        }),
      )
    }
    editing.value = false
    // A purchase of another year: show that year (the watch reloads), else reload here
    const savedYear = Number(form.expense_date.slice(0, 4))
    if (savedYear !== year.value) year.value = savedYear
    else await data.reload()
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

const removing = ref<number | null>(null)

function remove(e: Expense) {
  confirm.require({
    message: t('expenses.deleteConfirm', {
      what: e.description || t(`expenses.type.${e.entry_type}`),
      amount: money(e.amount, lang.value),
      date: day(e.expense_date),
    }),
    accept: async () => {
      if (removing.value !== null) return
      removing.value = e.id
      try {
        await call(
          api.DELETE('/api/apartments/{apartment_id}/expenses/{expense_id}/', {
            params: { path: { apartment_id: session.apartmentId!, expense_id: e.id } },
          }),
        )
        await data.reload()
      } catch (error) {
        feedback.fail(error)
      } finally {
        removing.value = null
      }
    },
  })
}

function rollover() {
  confirm.require({
    message: t('expenses.rolloverConfirm', { year: year.value, next: year.value + 1 }),
    accept: async () => {
      try {
        await call(
          api.POST('/api/apartments/{apartment_id}/expenses/rollover-year/', {
            params: { path: { apartment_id: session.apartmentId! } },
            body: { billing_year: year.value },
          }),
        )
        feedback.done(t('expenses.rolledOver', { next: year.value + 1 }))
        year.value += 1
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}
/** 1-5 January the queue of the new year does not know the differences of the old one yet. */
const waitsForOldYear = computed(
  () => year.value === thisYear && today().slice(5) < '01-06' && residents.value.length > 1
    && !data.data.value?.expenses.some((e) => e.entry_type === 'YEAR_ROLLOVER'),
)
const note = computed(() => {
  if (closed.value) return t('expenses.closed', { year: year.value, next: year.value + 1 })
  if (closesItself.value) return t('expenses.closesItself', { year: year.value, next: year.value + 1 })
  return waitsForOldYear.value ? t('expenses.waitsForOldYear', { previous: year.value - 1 }) : ''
})
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('expenses.title')" :description="t(session.isFamily ? 'pages.family.expenses' : 'pages.expenses')" photo="kitchen">
      <UiSelect v-model="year" class="w-auto" :options="years" :aria-label="t('expenses.year')" />
      <UiButton @click="edit(null)">
        <Plus class="size-4" />
        {{ t('expenses.add') }}
      </UiButton>
    </PageHeader>

    <UiSkeleton v-if="data.loading.value && !data.data.value" height="10rem" />
    <p v-else-if="data.error.value" class="text-sm text-alert">
      {{ errorMessage(data.error.value) }}
    </p>

    <template v-if="data.data.value">
      <section class="card p-5">
        <div class="mb-3 flex flex-wrap items-baseline justify-between gap-2">
          <h2 class="font-semibold">
            {{ t(session.isFamily ? 'expenses.spentIn' : 'expenses.balance', { year: data.data.value.summary.billing_year }) }}
          </h2>
          <span class="num text-sm text-muted">{{ t('expenses.total', { amount: money(data.data.value.summary.total, lang) }) }}</span>
        </div>
        <p v-if="!residents.length" class="text-sm text-muted">
          {{ t('expenses.noResidents') }}
        </p>
        <ul class="flex flex-col gap-3">
          <li v-for="r in spenders" :key="r.user_id">
            <div class="flex items-center justify-between gap-2 text-sm">
              <span class="inline-flex items-center gap-1.5" :class="r.is_next && !session.isFamily ? 'font-semibold text-brand' : ''">
                <PersonBadge :name="r.display_name" :color="r.color_hex" :bold="r.is_next && !session.isFamily" />
                <span v-if="r.is_next && !session.isFamily" class="rounded-full bg-tint px-2 py-0.5 text-xs text-accent">{{ t('expenses.next') }}</span>
              </span>
              <span class="num font-medium">{{ money(r.total, lang) }}</span>
            </div>
            <div class="mt-1 h-2 overflow-hidden rounded-full bg-line">
              <div class="h-full rounded-full transition-all" :style="{ width: `${progress(r.total, highest) * 100}%`, backgroundColor: r.color_hex }" />
            </div>
          </li>
        </ul>
        <div v-if="!session.isFamily && (note || canClose)" class="mt-4 flex flex-wrap items-center justify-end gap-3 border-t border-line pt-3">
          <p v-if="note" class="mr-auto text-sm text-pretty text-muted">
            {{ note }}
          </p>
          <UiButton v-if="canClose" variant="outline" size="sm" @click="rollover">
            {{ t('expenses.rollover', { next: year + 1 }) }}
          </UiButton>
        </div>
      </section>

      <section class="card">
        <p v-if="!data.data.value.expenses.length" class="p-6 text-center text-sm text-muted">
          {{ t('expenses.empty') }}
        </p>
        <template v-else>
          <!-- Phone: one entry per row, the amount next to what was bought -->
          <ul class="divide-y divide-line sm:hidden">
            <li v-for="e in data.data.value.expenses" :key="e.id" class="flex items-center gap-3 px-4 py-3 text-sm">
              <div class="min-w-0 flex-1">
                <p class="font-medium">
                  {{ e.description || t(`expenses.type.${e.entry_type}`) }}
                  <span v-if="e.entry_type !== 'PURCHASE' && e.description" class="ml-1 rounded-full bg-canvas px-2 py-0.5 text-xs text-muted">{{ t(`expenses.type.${e.entry_type}`) }}</span>
                </p>
                <p class="mt-0.5 flex flex-wrap items-center gap-1 text-xs text-muted">
                  <span>{{ day(e.expense_date) }}</span>
                  <span>·</span>
                  <PersonBadge :name="e.paid_by_name" :color="e.paid_by_color" />
                </p>
              </div>
              <span class="num font-semibold whitespace-nowrap">{{ money(e.amount, lang) }}</span>
              <div v-if="canChange(e)" class="flex">
                <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="edit(e)">
                  <Pencil class="size-4" />
                </UiButton>
                <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" :loading="removing === e.id" @click="remove(e)">
                  <Trash2 class="size-4" />
                </UiButton>
              </div>
            </li>
          </ul>
          <table class="num hidden w-full text-sm sm:table">
            <thead class="text-left text-xs text-muted">
              <tr>
                <th class="px-4 py-2 font-medium">
                  {{ t('expenses.date') }}
                </th>
                <th class="px-4 py-2 font-medium">
                  {{ t('expenses.who') }}
                </th>
                <th class="px-4 py-2 font-medium">
                  {{ t('expenses.what') }}
                </th>
                <th class="px-4 py-2 text-right font-medium">
                  {{ t('expenses.amount') }}
                </th>
                <th class="px-4 py-2" />
              </tr>
            </thead>
            <tbody class="divide-y divide-line">
              <tr v-for="e in data.data.value.expenses" :key="e.id">
                <td class="px-4 py-2">
                  {{ day(e.expense_date) }}
                </td>
                <td class="px-4 py-2">
                  <PersonBadge :name="e.paid_by_name" :color="e.paid_by_color" />
                </td>
                <td class="px-4 py-2">
                  {{ e.description || t(`expenses.type.${e.entry_type}`) }}
                  <span v-if="e.entry_type !== 'PURCHASE' && e.description" class="ml-1 rounded-full bg-canvas px-2 py-0.5 text-xs text-muted">{{ t(`expenses.type.${e.entry_type}`) }}</span>
                </td>
                <td class="px-4 py-2 text-right font-medium">
                  {{ money(e.amount, lang) }}
                </td>
                <td class="px-2 py-1 text-right whitespace-nowrap">
                  <template v-if="canChange(e)">
                    <UiButton variant="ghost" size="sm" icon :aria-label="t('common.edit')" @click="edit(e)">
                      <Pencil class="size-4" />
                    </UiButton>
                    <UiButton variant="danger" size="sm" icon :aria-label="t('common.delete')" :loading="removing === e.id" @click="remove(e)">
                      <Trash2 class="size-4" />
                    </UiButton>
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </template>
      </section>
    </template>

    <UiDialog v-model:visible="editing" :header="expense ? t('expenses.edit') : t('expenses.add')" width="sm">
      <form class="grid gap-4 sm:grid-cols-2" @submit.prevent="save">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('expenses.date') }}
          <input v-model="form.expense_date" type="date" required class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('expenses.amount') }}
          <DecimalInput v-model="form.amount" :signed="form.entry_type === 'ADJUSTMENT'" required />
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
          {{ t('expenses.what') }}
          <input v-model="form.description" maxlength="200" class="field">
        </label>
        <template v-if="session.canManage('EXPENSES')">
          <label class="flex flex-col gap-1.5 text-sm font-medium">
            {{ t('expenses.who') }}
            <UiSelect v-model="form.paid_by_id" :options="residents.map((o) => ({ value: o.user_id, label: o.display_name }))" />
          </label>
          <label v-if="!expense && !session.isFamily" class="flex flex-col gap-1.5 text-sm font-medium">
            {{ t('expenses.kind') }}
            <UiSelect v-model="form.entry_type" :options="entryTypes" />
          </label>
        </template>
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

    <AuditPanel module="EXPENSES" :version="reloads" />
  </section>
</template>
