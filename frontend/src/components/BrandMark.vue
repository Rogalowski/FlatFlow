<script setup lang="ts">
/** The logo with the app name: Mieszko made of two homes, their lit windows for eyes, a crown between
 *  the roofs and a moustache cut out of the walls (drawn by `backend/scripts/brand_images.py`, also in
 *  `backend/config/templates/public/base.html`). Exactly 40 x 32 px: its edges lie on whole pixels,
 *  in another size they blur. The left home has a colour of its own (Mark), dark enough for its
 *  window in both themes. `compact`: the name only from the `md` width (a phone's top bar needs the
 *  room for the apartment switch). */
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const session = useSessionStore()
</script>

<template>
  <span class="inline-flex items-center gap-2.5 font-extrabold text-brand">
    <svg viewBox="0 0 40 32" class="h-[32px] w-[40px] shrink-0" aria-hidden="true">
      <path d="M12 2.6Q12 2 12.42 2.42L16 6L19.67 0.5Q20 0 20.33 0.5L24 6L27.58 2.42Q28 2 28 2.6L28 9L20 17L12 9z" fill="#ffd75e" />
      <path d="M2 16.2Q2 15 2.9 14.2L10.1 7.8Q11 7 11.9 7.8L20 15L21 15L21 32L3.2 32Q2 32 2 30.8z" class="fill-mark" />
      <path d="M20 15L28.1 7.8Q29 7 29.9 7.8L37.1 14.2Q38 15 38 16.2L38 30.8Q38 32 36.8 32L20 32z" fill="#ff5a3c" />
      <path d="M9 19v-4a2 2 0 0 1 4 0v4zM27 19v-4a2 2 0 0 1 4 0v4z" fill="#ffd75e" />
      <path d="M20 22.41C21.48 20.68 25.12 20.01 27.92 22.02C30.06 23.75 33.37 24.33 36.5 21.26C36.17 26.54 31.38 29.8 26.77 29.61C23.46 29.32 21.16 28.17 20 26.06C18.84 28.17 16.54 29.32 13.23 29.61C8.62 29.8 3.83 26.54 3.5 21.26C6.63 24.33 9.94 23.75 12.08 22.02C14.88 20.01 18.52 20.68 20 22.41z" class="fill-surface" />
    </svg>
    <span translate="no" class="text-xl tracking-tight" :class="compact ? 'sr-only md:not-sr-only' : ''">{{ session.config?.app_name }}</span>
  </span>
</template>
