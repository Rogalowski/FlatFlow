<script setup lang="ts">
/** The logo with the app name; `compact`: the name only from the `sm` width (a phone's top bar
 *  needs the room for the apartment switch). */
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const session = useSessionStore()
</script>

<template>
  <span class="inline-flex items-center gap-2 font-semibold text-forest">
    <svg viewBox="0 0 32 32" class="size-7" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-forest, #1B4332)" />
      <path d="M8 23V14l8-6 8 6v9h-5v-6h-6v6z" fill="var(--color-leaf, #E8F3EE)" />
      <path d="M16 8c3 3 3 7 0 10-3-3-3-7 0-10z" fill="var(--color-sage, #2D6A4F)" />
    </svg>
    <span class="text-lg tracking-tight" :class="compact ? 'sr-only sm:not-sr-only' : ''">{{ session.config?.app_name }}</span>
  </span>
</template>
