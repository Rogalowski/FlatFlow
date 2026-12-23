<script setup lang="ts">
/** The logo with the app name: two houses under one wall, the light on in the doors, their roofs
 *  the M of the name (drawn by `backend/scripts/brand_images.py`, also in
 *  `backend/config/templates/public/base.html`). Exactly 40 x 32 px: its edges lie on whole pixels,
 *  in another size they blur. `compact`:
 *  the name only from the `sm` width (a phone's top bar needs the room for the apartment switch). */
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const session = useSessionStore()
</script>

<template>
  <span class="inline-flex items-center gap-2.5 font-extrabold text-brand">
    <svg viewBox="0 0 40 32" class="h-[32px] w-[40px] shrink-0" aria-hidden="true">
      <path d="M0 15.4Q0 14 0.81 12.86L9.19 1.14Q10 0 10.81 1.14L20 14L21 14L21 32L1.4 32Q0 32 0 30.6z" fill="currentColor" />
      <path d="M20 14L29.19 1.14Q30 0 30.81 1.14L39.19 12.86Q40 14 40 15.4L40 30.6Q40 32 38.6 32L20 32z" fill="#ff5a3c" />
      <path d="M6 32v-10a4 4 0 0 1 8 0v10zM26 32v-10a4 4 0 0 1 8 0v10z" fill="#ffd75e" />
    </svg>
    <span translate="no" class="text-xl tracking-tight" :class="compact ? 'sr-only sm:not-sr-only' : ''">{{ session.config?.app_name }}</span>
  </span>
</template>
