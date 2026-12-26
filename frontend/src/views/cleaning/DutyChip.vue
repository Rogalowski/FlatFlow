<script setup lang="ts">
/** A duty in the calendar: a stripe in the colour of the duty, whether it is done, its name, and
 *  who does it in their own colours. The text stands on the page's surface, never on a colour
 *  somebody picked. */
import { computed } from 'vue'

import PersonPill from '@/components/PersonPill.vue'
import { useSessionStore } from '@/stores/session'
import type { Assignment } from '@/views/cleaning/cleaning'
import DutyCheck from '@/views/cleaning/DutyCheck.vue'

const props = defineProps<{ duty: Assignment; compact?: boolean }>()
const emit = defineEmits<{ select: []; changed: [] }>()
const session = useSessionStore()
const done = computed(() => props.duty.status === 'DONE')
const mine = computed(() => props.duty.users.some((u) => u.id === session.me?.id))
</script>

<template>
  <div
    class="flex max-w-full min-w-0 items-stretch overflow-hidden rounded-lg border bg-surface text-sm transition-colors hover:border-accent has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-accent"
    :class="mine ? 'border-brand ring-1 ring-brand' : 'border-line'"
  >
    <span class="w-1.5 shrink-0 border-r border-ink/20 sm:w-2" aria-hidden="true" :style="{ backgroundColor: duty.color_hex }" />
    <div class="flex min-w-0 flex-1" :class="compact ? 'max-sm:flex-col' : ''">
      <DutyCheck :duty="duty" class="pr-1 pl-2" :class="compact ? 'max-sm:h-6 max-sm:pl-1' : ''" @changed="emit('changed')" />
      <button
        type="button"
        class="flex min-w-0 flex-1 cursor-pointer flex-wrap items-center gap-1 px-1 py-1 text-left focus-visible:outline-none sm:gap-x-2 sm:pr-2"
        :title="`${duty.duty_name}: ${duty.users.map((u) => u.display_name).join(', ')}`"
        @click="emit('select')"
      >
        <span class="max-w-full truncate font-semibold" :class="done ? 'text-muted line-through' : 'text-ink'">{{ duty.duty_name }}</span>
        <PersonPill v-for="u in duty.users" :key="u.id" :name="u.display_name" :color="u.color_hex" :compact="compact" />
      </button>
    </div>
  </div>
</template>
