<script setup lang="ts">
/** An empty list (L5 of stage 11): a small landscape, what is missing and, in the slot, what to
 *  do about it. */
import { art } from '@/lib/art'
defineProps<{ title: string; hint?: string }>()
</script>

<template>
  <div class="flex flex-col items-center gap-3 px-6 py-10 text-center">
    <img :src="art('hills')" alt="" aria-hidden="true" class="h-24 w-44 rounded-2xl object-cover ring-1 ring-line">
    <p class="font-semibold text-ink">
      {{ title }}
    </p>
    <p v-if="hint" class="max-w-sm text-sm text-muted">
      {{ hint }}
    </p>
    <slot />
  </div>
</template>
