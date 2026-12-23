<script setup lang="ts" generic="T extends string">
/** One choice out of a few views (Month / Week / List): a row of toggle buttons. */
import type { Option } from '@/components/ui/UiSelect.vue'

defineProps<{ options: Option<T>[]; label?: string }>()
const model = defineModel<T>({ required: true })
</script>

<template>
  <div class="inline-flex rounded-lg border border-line bg-surface p-0.5" role="group" :aria-label="label">
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      class="rounded-md px-3 py-1.5 text-sm font-medium transition-colors"
      :class="option.value === model ? 'bg-brand text-on-fill' : 'text-muted hover:text-ink'"
      :aria-pressed="option.value === model"
      @click="model = option.value"
    >
      {{ option.label }}
    </button>
  </div>
</template>
