<script setup lang="ts">
/** The logo with the app name: two houses side by side, the lights on (the same shapes in
 *  `backend/scripts/brand_images.py` and `backend/config/templates/public/base.html`). `compact`:
 *  the name only from the `sm` width (a phone's top bar needs the room for the apartment switch). */
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const session = useSessionStore()
</script>

<template>
  <span class="inline-flex items-center gap-2.5 font-extrabold text-brand">
    <svg viewBox="0 0 40 39" class="h-8 w-auto shrink-0" aria-hidden="true">
      <path d="M0 12 9.5 0 19 12v27H0z" fill="currentColor" />
      <path d="M21 12 30.5 0 40 12v27H21z" fill="#ff5a3c" />
      <path d="M5 23h9v9H5zM26 23h9v9h-9z" fill="#ffd75e" />
    </svg>
    <span translate="no" class="text-xl tracking-tight" :class="compact ? 'sr-only sm:not-sr-only' : ''">{{ session.config?.app_name }}</span>
  </span>
</template>
