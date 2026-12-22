<script setup lang="ts">
/** The logo with the app name: a K read as a floor plan (a wall, the arc of an opening door, a
 *  quarter; the same shapes in `backend/scripts/brand_images.py`). `compact`: the name only from
 *  the `sm` width (a phone's top bar needs the room for the apartment switch). */
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const session = useSessionStore()
</script>

<template>
  <span class="inline-flex items-center gap-2.5 font-bold text-forest">
    <svg viewBox="0 0 32 32" class="size-8" aria-hidden="true">
      <rect width="32" height="32" rx="8" fill="var(--color-forest, #1B4332)" />
      <path d="M13.5 16a10 10 0 0 1 10 10h-10z" fill="color-mix(in srgb, var(--color-sage, #2D6A4F) 60%, var(--color-leaf, #E8F3EE))" />
      <path d="M8.5 6h5v5a5 5 0 0 0 5-5h5a10 10 0 0 1-10 10v10h-5z" fill="var(--color-leaf, #E8F3EE)" />
    </svg>
    <span translate="no" class="text-xl tracking-tight" :class="compact ? 'sr-only sm:not-sr-only' : ''">{{ session.config?.app_name }}</span>
  </span>
</template>
