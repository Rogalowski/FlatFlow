<script setup lang="ts">
/** The icon of a section on a tile in the section's own colour. */
import type { LucideIcon } from '@lucide/vue'

import type { Tone } from '@/navigation'

defineProps<{ icon: LucideIcon; tone: Tone }>()

/** Whole class names: Tailwind finds them in the source. */
const TONES: Record<Tone, string> = {
  billing: 'bg-strong text-tone-billing',
  expenses: 'bg-tone-expenses text-on-tone',
  cleaning: 'bg-tone-cleaning text-on-tone',
  maintenance: 'bg-tone-maintenance text-on-tone',
  waste: 'bg-tone-waste text-on-tone',
  other: 'bg-tint text-brand',
}
</script>

<template>
  <span class="grid size-8 shrink-0 place-items-center rounded-lg" :class="TONES[tone]" aria-hidden="true">
    <component :is="icon" class="size-4.5" />
  </span>
</template>
