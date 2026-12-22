<script setup lang="ts">
/** One week (Monday to Sunday): the whole-week duties above the seven days with their own duties. */
import { Plus } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { calendarNames } from '@/i18n/calendar'
import { isLocale } from '@/i18n'
import { day } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import { weekDays, type Assignment, type Slot } from '@/views/cleaning/cleaning'

const props = defineProps<{ monday: string; week: Slot | null; today: string; month?: string; large?: boolean }>()
const emit = defineEmits<{ select: [assignment: Assignment]; add: [monday: string, date: string | null]; skip: [monday: string] }>()

const { t, locale } = useI18n()
const session = useSessionStore()
const days = computed(() => weekDays(props.monday))
const current = computed(() => days.value.includes(props.today))
const dayNames = computed(() => calendarNames(isLocale(locale.value) ? locale.value : 'pl').weekdaysShort)
const whole = computed(() => props.week?.assignments.filter((a) => !a.assigned_date) ?? [])

function onDay(date: string): Assignment[] {
  return props.week?.assignments.filter((a) => a.assigned_date === date) ?? []
}

function mine(a: Assignment): boolean {
  return a.users.some((u) => u.id === session.me?.id)
}

function pillColor(a: Assignment): string {
  return a.users.length === 1 ? a.users[0]!.color_hex : a.color_hex
}
</script>

<template>
  <div class="rounded-xl border" :class="current ? 'border-sage bg-leaf' : 'border-line bg-surface'">
    <div class="flex flex-wrap items-center gap-2 px-3 pt-2 pb-1">
      <span class="text-xs font-semibold text-muted">
        {{ t('cleaning.week', { from: day(days[0]), to: day(days[6]) }) }}
      </span>
      <span v-if="current" class="rounded-full bg-sage px-2 text-[11px] font-semibold text-white">{{ t('cleaning.thisWeek') }}</span>
      <span v-if="week?.is_skipped" class="rounded-full bg-canvas px-2 text-[11px] font-semibold text-muted">{{ t('cleaning.nobody') }}</span>
      <template v-if="session.isOwner">
        <button type="button" class="ml-auto text-xs font-medium text-sage hover:underline" @click="emit('skip', monday)">
          {{ week?.is_skipped ? t('cleaning.unskip') : t('cleaning.skip') }}
        </button>
        <button
          v-if="!week?.is_skipped"
          type="button"
          class="flex items-center gap-0.5 text-xs font-medium text-sage hover:underline"
          @click="emit('add', monday, null)"
        >
          <Plus class="size-3.5" />{{ t('cleaning.addWeekDuty') }}
        </button>
      </template>
      <button
        v-else-if="!week?.is_skipped"
        type="button"
        class="ml-auto flex items-center gap-0.5 text-xs font-medium text-sage hover:underline"
        @click="emit('add', monday, null)"
      >
        <Plus class="size-3.5" />{{ t('cleaning.bookWeek') }}
      </button>
    </div>
    <div v-if="whole.length" class="flex flex-wrap gap-1.5 px-3 pb-2">
      <button
        v-for="a in whole"
        :key="a.id"
        type="button"
        class="rounded-md px-2 py-1 text-left text-xs font-medium text-white"
        :class="[a.status === 'DONE' ? 'opacity-60 line-through' : '', mine(a) ? 'ring-2 ring-forest ring-offset-1' : '']"
        :style="{ backgroundColor: pillColor(a) }"
        @click="emit('select', a)"
      >
        <span v-if="a.users.length === 1" class="inline-flex items-center gap-1.5">
          <span
            class="size-2 shrink-0 rounded-full ring-1 ring-white/75"
            aria-hidden="true"
            :style="{ backgroundColor: a.color_hex }"
          />
          <span>{{ a.duty_name }}: {{ a.users[0]!.display_name }}</span>
        </span>
        <span v-else class="inline-flex flex-wrap items-center gap-x-1.5">
          <span>{{ a.duty_name }}:</span>
          <span v-for="(u, idx) in a.users" :key="u.id" class="inline-flex items-center gap-1">
            <span
              class="size-2 shrink-0 rounded-full ring-1 ring-white/75"
              aria-hidden="true"
              :style="{ backgroundColor: u.color_hex }"
            />
            <span>{{ u.display_name }}<template v-if="idx < a.users.length - 1">,</template></span>
          </span>
        </span>
      </button>
    </div>
    <div class="grid grid-cols-7 border-t border-line/70">
      <div
        v-for="(date, i) in days"
        :key="date"
        class="flex flex-col gap-1 border-line/70 p-1"
        :class="[large ? 'min-h-28' : 'min-h-14', i ? 'border-l' : '', month && !date.startsWith(month) ? 'opacity-40' : '', date === today ? 'bg-surface/70' : '']"
      >
        <span class="flex items-center justify-between text-[11px] text-muted">
          <span :class="date === today ? 'font-bold text-forest' : ''">{{ large ? `${dayNames[i]} ${date.slice(8)}` : date.slice(8) }}</span>
          <button
            v-if="large && !week?.is_skipped"
            type="button"
            class="text-sage"
            :aria-label="session.isOwner ? t('cleaning.addDayDuty') : t('cleaning.bookDay')"
            @click="emit('add', monday, date)"
          >
            <Plus class="size-3.5" />
          </button>
        </span>
        <button
          v-for="a in onDay(date)"
          :key="a.id"
          type="button"
          class="truncate rounded px-1 py-0.5 text-left text-[11px] font-medium text-white"
          :class="[a.status === 'DONE' ? 'opacity-60 line-through' : '', mine(a) ? 'ring-2 ring-forest' : '']"
          :style="{ backgroundColor: pillColor(a) }"
          :title="`${a.duty_name}: ${a.users.map((u) => u.display_name).join(', ')}`"
          @click="emit('select', a)"
        >
          {{ a.duty_name }}<template v-if="large">
            : {{ a.users.map((u) => u.display_name).join(', ') }}
          </template>
        </button>
      </div>
    </div>
  </div>
</template>
