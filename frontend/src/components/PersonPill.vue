<script setup lang="ts">
/** A person as a filled label in their colour, the text black or white: readable on any colour.
 *  `compact`: only the first letter on a phone (the cells of the calendar are narrow there). */
import { computed } from 'vue'

import { textOn } from '@/lib/theme'

const props = defineProps<{ name: string; color: string; compact?: boolean }>()
const style = computed(() => ({ backgroundColor: props.color, color: textOn(props.color) }))
</script>

<template>
  <span class="inline-flex max-w-full min-w-0 items-center rounded-full px-2 py-0.5 text-sm leading-5 font-semibold ring-1 ring-ink/20 ring-inset" :style="style">
    <template v-if="compact">
      <span class="sm:hidden" aria-hidden="true">{{ name.slice(0, 1) }}</span>
      <span class="sr-only truncate sm:not-sr-only">{{ name }}</span>
    </template>
    <span v-else class="truncate">{{ name }}</span>
  </span>
</template>
