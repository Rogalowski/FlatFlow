<script setup lang="ts">
/**
 * The cleaning calendar: [Month] / [Week] / [List]. Whole-week duties by default, day duties for
 * one or more people; DONE, bookings of residents, swaps (in the calendar at once, the other
 * person confirms) and, for the owner, weeks, duties, "nobody" weeks, requests with a note and
 * the rotation generator.
 */
import { ChevronLeft, ChevronRight, Repeat, Settings2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, isOffline } from '@/api/client'
import PageHeader from '@/components/PageHeader.vue'
import PersonPill from '@/components/PersonPill.vue'
import StatusTag from '@/components/StatusTag.vue'
import { isLocale } from '@/i18n'
import { calendarNames, weekdaysFrom } from '@/i18n/calendar'
import { addDays, addMonths, firstOfMonth, weekOf } from '@/lib/dates'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { day, today } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { useNotificationsStore, type Swap } from '@/stores/notifications'
import { useOverlayStore } from '@/stores/overlays'
import { useSessionStore } from '@/stores/session'
import AssignmentDialog from '@/views/cleaning/AssignmentDialog.vue'
import BookingDialog from '@/views/cleaning/BookingDialog.vue'
import CalendarRow from '@/views/cleaning/CalendarRow.vue'
import { canCopy, type Assignment } from '@/views/cleaning/cleaning'
import DutiesDialog from '@/views/cleaning/DutiesDialog.vue'
import DutyCheck from '@/views/cleaning/DutyCheck.vue'
import EditAssignmentDialog from '@/views/cleaning/EditAssignmentDialog.vue'
import RotationDialog from '@/views/cleaning/RotationDialog.vue'
import SwapDialog from '@/views/cleaning/SwapDialog.vue'

type Mode = 'month' | 'week' | 'list'
const LIST_WEEKS = 8

const { t, locale } = useI18n()
const session = useSessionStore()
const bell = useNotificationsStore()
const overlays = useOverlayStore()
const feedback = useFeedback()
const confirm = useConfirm()
const now = today()
const mode = ref<Mode>('month')
const anchor = ref(now)
const modes = computed(() => (['month', 'week', 'list'] as const).map((value) => ({ value, label: t(`cleaning.mode.${value}`) })))

/** The first days of the weeks shown and the date range loaded for them. */
const starts = computed(() => {
  if (mode.value === 'week') return [weekOf(anchor.value, session.weekStartsOn)]
  const first = mode.value === 'month' ? weekOf(firstOfMonth(anchor.value), session.weekStartsOn) : weekOf(anchor.value, session.weekStartsOn)
  const last = mode.value === 'month' ? addDays(addMonths(anchor.value, 1), -1) : addDays(first, 7 * (LIST_WEEKS - 1))
  const weeks: string[] = []
  for (let m = first; m <= last; m = addDays(m, 7)) weeks.push(m)
  return weeks
})
const names = computed(() => calendarNames(isLocale(locale.value) ? locale.value : 'pl'))
const title = computed(() => {
  if (mode.value === 'month') {
    return `${names.value.months[Number(anchor.value.slice(5, 7)) - 1]} ${anchor.value.slice(0, 4)}`
  }
  const first = starts.value[0]!
  return `${day(first)} – ${day(addDays(starts.value.at(-1)!, 6))}`
})

const data = useLoad(async () => {
  const path = { apartment_id: session.apartmentId! }
  // With the week before the first one: its duties can be copied
  const weeks = starts.value
  const range = { date_from: addDays(weeks[0]!, -7), date_to: addDays(weeks.at(-1)!, 6) }
  const [slots, duties, tenancies, swaps] = await Promise.all([
    call(api.GET('/api/apartments/{apartment_id}/cleaning-slots/', { params: { path, query: range } })),
    call(api.GET('/api/apartments/{apartment_id}/cleaning-duties/', { params: { path } })),
    call(api.GET('/api/apartments/{apartment_id}/tenancies/', { params: { path } })),
    call(api.GET('/api/cleaning-swaps/', { params: { query: { apartment_id: session.apartmentId! } } })),
  ])
  return { weeks, slots, duties, tenancies, swaps }
})
watch([() => session.apartmentId, starts, () => session.profileVersion], data.reload, { immediate: true })

const loaded = computed(() => data.data.value?.slots ?? [])
const slots = computed(() => loaded.value.filter((s) => s.week_start >= starts.value[0]!))
const slotOf = (start: string) => loaded.value.find((s) => s.week_start === start) ?? null
/** Not while other weeks are loading: a week not loaded yet looks empty. */
const copyable = (start: string) => data.data.value?.weeks === starts.value && canCopy(slotOf(addDays(start, -7)), slotOf(start))
const pending = computed(() => (data.data.value?.swaps ?? []).filter((s) => s.status === 'PENDING'))
const listed = computed(() =>
  slots.value.flatMap((s) => s.assignments).sort((a, b) => (a.assigned_date ?? a.week_start).localeCompare(b.assigned_date ?? b.week_start)),
)

function move(step: number) {
  anchor.value = mode.value === 'month' ? addMonths(anchor.value, step) : addDays(anchor.value, 7 * step)
}

// Dialogs
const selected = ref<Assignment | null>(null)
const editing = ref(false)
const editStart = ref(now)
const editDate = ref<string | null>(null)
const editAssignment = ref<Assignment | null>(null)
const swapping = ref(false)
const swapFor = ref<Assignment | null>(null)
const swapAsOwner = ref(false)
const booking = ref(false)
const rotation = ref(false)
const duties = ref(false)

function add(start: string, date: string | null) {
  editStart.value = start
  editDate.value = date
  editAssignment.value = null
  if (session.canManage('CLEANING')) editing.value = true
  else booking.value = true
}

function edit() {
  const a = selected.value!
  selected.value = null
  editStart.value = a.week_start
  editDate.value = a.assigned_date
  editAssignment.value = a
  editing.value = true
}

function proposeSwap(asOwner = false) {
  swapFor.value = selected.value
  swapAsOwner.value = asOwner
  selected.value = null
  swapping.value = true
}

function unbook() {
  const a = selected.value!
  selected.value = null
  void act(() => call(api.DELETE('/api/cleaning-bookings/{assignment_id}/', { params: { path: { assignment_id: a.id } } })))
}

async function act(request: () => Promise<unknown>) {
  try {
    await request()
  } catch (error) {
    feedback.fail(error)
    if (isOffline(error)) return
  }
  // Also after a refusal: somebody else may have changed the calendar meanwhile
  await data.reload()
}

async function setStatus(status: 'DONE' | 'PENDING') {
  const a = selected.value!
  selected.value = null
  await act(() => call(api.PATCH('/api/cleaning-assignments/{assignment_id}/status/', { params: { path: { assignment_id: a.id } }, body: { status } })))
}

function remove() {
  const a = selected.value!
  selected.value = null
  confirm.require({
    message: t('cleaning.deleteDuty', { duty: a.duty_name }),
    accept: () =>
      act(() =>
        call(
          api.DELETE('/api/apartments/{apartment_id}/cleaning-assignments/{assignment_id}/', {
            params: { path: { apartment_id: session.apartmentId!, assignment_id: a.id } },
          }),
        ),
      ),
  })
}

async function toggleSkip(start: string) {
  const slot = slotOf(start)
  const apartment_id = session.apartmentId!
  await act(() =>
    slot
      ? call(api.PATCH('/api/apartments/{apartment_id}/cleaning-slots/{slot_id}/', { params: { path: { apartment_id, slot_id: slot.id } }, body: { is_skipped: !slot.is_skipped } }))
      : call(api.POST('/api/apartments/{apartment_id}/cleaning-slots/', { params: { path: { apartment_id } }, body: { week_start: start, is_skipped: true } })),
  )
}

const copying = ref(false)
async function copyWeek(week_start: string) {
  if (copying.value) return
  copying.value = true
  await act(async () => {
    await call(api.POST('/api/apartments/{apartment_id}/cleaning-slots/copy-week/', { params: { path: { apartment_id: session.apartmentId! } }, body: { week_start } }))
    feedback.done(t('cleaning.weekCopied'))
  })
  copying.value = false
}

const dayNames = computed(() => weekdaysFrom(isLocale(locale.value) ? locale.value : 'pl', session.weekStartsOn))
const firstDays = computed(() => names.value.weekdays.map((label, value) => ({ value, label })))
/** The select shows the choice while the question is open; a "no" puts the saved day back. */
const firstDay = ref(session.weekStartsOn)
watch([() => session.weekStartsOn, () => overlays.question], ([saved, question]) => {
  if (!question) firstDay.value = saved
})

function changeFirstDay() {
  const week_starts_on = firstDay.value
  confirm.require({
    message: t('cleaning.firstDayConfirm', { day: names.value.weekdays[week_starts_on] }),
    accept: () =>
      act(async () => {
        await call(api.PUT('/api/apartments/{apartment_id}/cleaning-week/', { params: { path: { apartment_id: session.apartmentId! } }, body: { week_starts_on } }))
        await session.refreshMe()
      }),
  })
}

async function answer(swap: Swap, accept: boolean) {
  await act(() => bell.respond(swap, accept))
}

async function withdraw(swap: Swap) {
  await act(() => call(api.POST('/api/cleaning-swaps/{swap_id}/cancel/', { params: { path: { swap_id: swap.id } } })))
}

function swapWhen(swap: Swap): string {
  return swap.assigned_date ? day(swap.assigned_date) : t('cleaning.week', { from: day(swap.week_start), to: day(addDays(swap.week_start, 6)) })
}
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('cleaning.title')" :description="t('pages.cleaning')" photo="bathroom">
      <template v-if="session.canManage('CLEANING')" #default>
        <UiButton variant="outline" @click="rotation = true">
          <Repeat class="size-4" />
          {{ t('cleaning.rotation') }}
        </UiButton>
        <UiButton variant="outline" @click="duties = true">
          <Settings2 class="size-4" />
          {{ t('cleaning.duties') }}
        </UiButton>
      </template>
    </PageHeader>

    <section v-if="pending.length" class="card flex flex-col gap-2 p-4">
      <h2 class="text-sm font-semibold text-warn">
        {{ t('cleaning.pendingSwaps') }}
      </h2>
      <div v-for="swap in pending" :key="swap.id" class="flex flex-wrap items-center gap-2 text-sm">
        <span>
          {{ t('cleaning.swapLine', { from: swap.from_user.display_name, to: swap.target_user.display_name, duty: swap.duty_name }) }}
          <span class="text-muted">({{ swapWhen(swap) }})</span>
          <span v-if="swap.message" class="ml-1.5 text-muted">{{ t('cleaning.quoted', { text: swap.message }) }}</span>
        </span>
        <span class="ml-auto flex gap-2">
          <template v-if="swap.target_user.id === session.me?.id">
            <UiButton size="sm" @click="answer(swap, true)">
              {{ t('notifications.accept') }}
            </UiButton>
            <UiButton variant="outline" size="sm" @click="answer(swap, false)">
              {{ t('notifications.reject') }}
            </UiButton>
          </template>
          <UiButton v-else-if="swap.requester.id === session.me?.id" variant="ghost" size="sm" @click="withdraw(swap)">
            {{ t('cleaning.withdraw') }}
          </UiButton>
          <StatusTag v-else status="PENDING" />
        </span>
      </div>
    </section>

    <div class="flex flex-wrap items-center gap-2">
      <UiSegmented v-model="mode" :options="modes" :label="t('cleaning.title')" />
      <label v-if="session.canManage('CLEANING')" class="flex items-center gap-2 text-sm text-muted">
        {{ t('cleaning.firstDay') }}
        <UiSelect v-model="firstDay" class="w-auto" :options="firstDays" required @change="changeFirstDay" />
      </label>
      <div class="ml-auto flex items-center gap-1">
        <UiButton variant="ghost" icon :aria-label="t('cleaning.previous')" @click="move(-1)">
          <ChevronLeft class="size-5" />
        </UiButton>
        <span class="min-w-44 text-center font-semibold text-brand">{{ title }}</span>
        <UiButton variant="ghost" icon :aria-label="t('cleaning.next')" @click="move(1)">
          <ChevronRight class="size-5" />
        </UiButton>
        <UiButton variant="ghost" size="sm" @click="anchor = now">
          {{ t('cleaning.today') }}
        </UiButton>
      </div>
    </div>

    <UiSkeleton v-if="data.loading.value && !data.data.value" height="20rem" />
    <p v-else-if="data.error.value" class="text-sm text-alert">
      {{ errorMessage(data.error.value) }}
    </p>

    <div v-else-if="mode !== 'list'" class="flex flex-col gap-2.5">
      <div v-if="mode === 'month'" class="-mb-1 grid grid-cols-7 px-px text-sm font-semibold text-muted" aria-hidden="true">
        <span v-for="name in dayNames" :key="name" class="px-1.5 first-letter:uppercase">{{ name }}</span>
      </div>
      <CalendarRow
        v-for="start in starts"
        :key="start"
        :start="start"
        :week="slotOf(start)"
        :today="now"
        :month="mode === 'month' ? anchor.slice(0, 7) : undefined"
        :large="mode === 'week'"
        :copyable="copyable(start)"
        @select="(a) => (selected = a)"
        @add="add"
        @skip="toggleSkip"
        @copy="copyWeek"
        @changed="data.reload"
      />
    </div>

    <ul v-else class="card divide-y divide-line">
      <li v-if="!listed.length" class="p-6 text-center text-sm text-muted">
        {{ t('cleaning.empty') }}
      </li>
      <li v-for="a in listed" :key="a.id" class="flex hover:bg-canvas">
        <DutyCheck :duty="a" class="pl-4" @changed="data.reload" />
        <button type="button" class="flex min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-3 px-4 py-3 text-left" @click="selected = a">
          <span class="h-7 w-2 rounded-sm ring-1 ring-ink/20" aria-hidden="true" :style="{ backgroundColor: a.color_hex }" />
          <span class="num w-48 text-sm text-muted">{{ a.assigned_date ? day(a.assigned_date) : t('cleaning.week', { from: day(a.week_start), to: day(addDays(a.week_start, 6)) }) }}</span>
          <span class="font-semibold">{{ a.duty_name }}</span>
          <span class="flex flex-wrap items-center gap-1.5">
            <PersonPill v-for="u in a.users" :key="u.id" :name="u.display_name" :color="u.color_hex" />
          </span>
          <StatusTag class="ml-auto" :status="a.status" />
        </button>
      </li>
    </ul>

    <template v-if="data.data.value">
      <AssignmentDialog
        :assignment="selected"
        @close="selected = null"
        @status="setStatus"
        @swap="proposeSwap()"
        @ask="proposeSwap(true)"
        @unbook="unbook"
        @edit="edit"
        @remove="remove"
      />
      <EditAssignmentDialog
        v-model:visible="editing"
        :start="editStart"
        :date="editDate"
        :week="slotOf(editStart)"
        :assignment="editAssignment"
        :duties="data.data.value.duties"
        :tenancies="data.data.value.tenancies"
        @saved="data.reload"
      />
      <SwapDialog v-model:visible="swapping" :assignment="swapFor" :slots="slots" :tenancies="data.data.value.tenancies" :owner="swapAsOwner" @sent="data.reload" />
      <BookingDialog v-model:visible="booking" :start="editStart" :date="editDate" :duties="data.data.value.duties" @saved="data.reload" />
      <RotationDialog v-model:visible="rotation" :duties="data.data.value.duties.filter((d) => d.is_active)" :tenancies="data.data.value.tenancies" @saved="data.reload" />
      <DutiesDialog v-model:visible="duties" :duties="data.data.value.duties" @changed="data.reload" />
    </template>
  </section>
</template>
