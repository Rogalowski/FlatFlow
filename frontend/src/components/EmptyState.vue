<script setup lang="ts">
/** An empty list: a room with a single chair, what is missing and, in the slot, what to do
 *  about it. */
import { room } from '@/lib/rooms'

defineProps<{ title: string; hint?: string }>()
</script>

<template>
  <div class="flex flex-col items-center gap-3 px-6 py-10 text-center">
    <div class="overflow-hidden rounded-xl">
      <img :src="room('empty')" alt="" width="480" height="320" class="quarter-tr h-28 w-42 object-cover">
    </div>
    <p class="font-semibold text-ink">
      {{ title }}
    </p>
    <p v-if="hint" class="max-w-sm text-sm text-muted">
      {{ hint }}
    </p>
    <slot />
  </div>
</template>
