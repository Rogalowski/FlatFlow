<script setup lang="ts">
/** The first letter of a person on their colour, next to the name (so hidden from a screen reader). */
import { computed } from 'vue'

import { textOn } from '@/lib/theme'

const props = defineProps<{ name: string; color: string }>()
const style = computed(() => ({ backgroundColor: props.color, color: textOn(props.color) }))
</script>

<template>
  <span class="grid size-9 shrink-0 place-items-center rounded-lg font-bold" aria-hidden="true" :style="style">{{ name.slice(0, 1) }}</span>
</template>
