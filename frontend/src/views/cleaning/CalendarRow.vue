<script setup lang="ts">
/** One week: the whole-week duties above the seven days with their own duties. `large`: the view of
 *  a single week, on a phone a list of its days. */
import { Copy, Plus } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { isLocale } from '@/i18n'
import { weekdaysFrom } from '@/i18n/calendar'
import { day } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import { weekDays, type Assignment, type Slot } from '@/views/cleaning/cleaning'
import DutyChip from '@/views/cleaning/DutyChip.vue'

const props = defineProps<{ start: string; week: Slot | null; today: string; month?: string; large?: boolean; copyable?: boolean }>()
const emit = defineEmits<{ select: [assignment: Assignment]; add: [start: string, date: string | null]; skip: [start: string]; copy: [start: string]; changed: [] }>()

const { t, locale } = useI18n()
const session = useSessionStore()
const days = computed(() => weekDays(props.start))
const current = computed(() => days.value.includes(props.today))
const dayNames = computed(() => weekdaysFrom(isLocale(locale.value) ? locale.value : 'pl', session.weekStartsOn))
const whole = computed(() => props.week?.assignments.filter((a) => !a.assigned_date) ?? [])

function onDay(date: string): Assignment[] {
  return props.week?.assignments.filter((a) => a.assigned_date === date) ?? []
}
</script>

<template>
  <div class="overflow-hidden rounded-xl border" :class="current ? 'border-accent bg-tint ring-1 ring-accent' : 'border-line bg-surface'">
    <div class="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2">
      <span class="num text-sm font-semibold" :class="current ? 'text-brand' : 'text-ink'">
        {{ t('cleaning.week', { from: day(days[0]), to: day(days[6]) }) }}
      </span>
      <span v-if="current" class="rounded-full bg-accent px-2 py-0.5 text-xs font-semibold text-on-fill">{{ t('cleaning.thisWeek') }}</span>
      <span v-if="week?.is_skipped" class="rounded-full bg-warn-tint px-2 py-0.5 text-xs font-semibold text-warn">{{ t('cleaning.nobody') }}</span>
      <template v-if="session.canManage('CLEANING')">
        <button type="button" class="ml-auto text-sm font-medium text-muted hover:text-brand hover:underline" @click="emit('skip', start)">
          {{ week?.is_skipped ? t('cleaning.unskip') : t('cleaning.skip') }}
        </button>
        <button
          v-if="copyable"
          type="button"
          class="flex items-center gap-1 text-sm font-medium text-accent hover:underline"
          @click="emit('copy', start)"
        >
          <Copy class="size-4" />{{ t('cleaning.copyWeek') }}
        </button>
        <button
          v-if="!week?.is_skipped"
          type="button"
          class="flex items-center gap-1 text-sm font-medium text-accent hover:underline"
          @click="emit('add', start, null)"
        >
          <Plus class="size-4" />{{ t('cleaning.addWeekDuty') }}
        </button>
      </template>
      <button
        v-else-if="!week?.is_skipped"
        type="button"
        class="ml-auto flex items-center gap-1 text-sm font-medium text-accent hover:underline"
        @click="emit('add', start, null)"
      >
        <Plus class="size-4" />{{ t('cleaning.bookWeek') }}
      </button>
    </div>
    <div v-if="whole.length" class="flex flex-wrap gap-2 px-3 pb-3">
      <DutyChip v-for="a in whole" :key="a.id" :duty="a" @select="emit('select', a)" @changed="emit('changed')" />
    </div>
    <div class="grid border-t border-line" :class="large ? 'grid-cols-1 sm:grid-cols-7' : 'grid-cols-7'">
      <div
        v-for="(date, i) in days"
        :key="date"
        class="flex min-w-0 gap-1.5 border-line p-1.5"
        :class="[
          large ? 'min-h-12 items-start sm:min-h-32 sm:flex-col sm:items-stretch' : 'min-h-16 flex-col',
          i ? (large ? 'border-t sm:border-t-0 sm:border-l' : 'border-l') : '',
          date === today ? 'bg-surface' : '',
        ]"
      >
        <span class="flex items-center justify-between gap-1 text-sm" :class="large ? 'w-20 shrink-0 sm:w-auto' : ''">
          <span class="flex items-center gap-1.5" :class="month && !date.startsWith(month) ? 'text-muted/60' : 'text-muted'">
            <span v-if="large" class="font-medium">{{ dayNames[i] }}</span>
            <span class="num" :class="date === today ? 'grid size-6 place-items-center rounded-full bg-brand font-bold text-on-fill' : 'font-medium'">{{ Number(date.slice(8)) }}</span>
          </span>
          <button
            v-if="large && !week?.is_skipped"
            type="button"
            class="rounded p-0.5 text-accent hover:bg-tint"
            :aria-label="session.canManage('CLEANING') ? t('cleaning.addDayDuty') : t('cleaning.bookDay')"
            @click="emit('add', start, date)"
          >
            <Plus class="size-4" />
          </button>
        </span>
        <span class="flex min-w-0 flex-col items-stretch gap-1.5" :class="large ? 'flex-1 sm:flex-none' : ''">
          <DutyChip v-for="a in onDay(date)" :key="a.id" :duty="a" :compact="!large" @select="emit('select', a)" @changed="emit('changed')" />
        </span>
      </div>
    </div>
  </div>
</template>
