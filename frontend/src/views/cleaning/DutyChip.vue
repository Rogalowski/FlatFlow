<script setup lang="ts">
/** A duty in the calendar: a stripe in the colour of the duty, its name, and who does it in their
 *  own colours. The text stands on the page's surface, never on a colour somebody picked. */
import { Check } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import PersonPill from '@/components/PersonPill.vue'
import { useSessionStore } from '@/stores/session'
import type { Assignment } from '@/views/cleaning/cleaning'

const props = defineProps<{ duty: Assignment; compact?: boolean }>()
const { t } = useI18n()
const session = useSessionStore()
const done = computed(() => props.duty.status === 'DONE')
const mine = computed(() => props.duty.users.some((u) => u.id === session.me?.id))
</script>

<template>
  <button
    type="button"
    class="flex max-w-full min-w-0 items-stretch overflow-hidden rounded-lg border bg-surface text-left text-sm transition-colors hover:border-accent focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
    :class="mine ? 'border-brand ring-1 ring-brand' : 'border-line'"
    :title="`${duty.duty_name}: ${duty.users.map((u) => u.display_name).join(', ')}`"
  >
    <span class="w-1.5 shrink-0 border-r border-ink/20 sm:w-2" aria-hidden="true" :style="{ backgroundColor: duty.color_hex }" />
    <span class="flex min-w-0 flex-1 flex-wrap items-center gap-1 px-1 py-1 sm:gap-x-2 sm:px-2">
      <span class="flex max-w-full min-w-0 items-center gap-1 font-semibold" :class="done ? 'text-muted' : 'text-ink'">
        <Check v-if="done" class="size-4 shrink-0 text-ok" :aria-label="t('status.DONE')" />
        <span class="truncate" :class="done ? 'line-through' : ''">{{ duty.duty_name }}</span>
      </span>
      <PersonPill v-for="u in duty.users" :key="u.id" :name="u.display_name" :color="u.color_hex" :compact="compact" />
    </span>
  </button>
</template>
