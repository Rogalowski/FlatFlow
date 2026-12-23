<script setup lang="ts">
/** Several choices out of a short list (people of a duty): checkboxes in a wrapping row. */
import type { Option } from '@/components/ui/UiSelect.vue'

defineProps<{ options: Option<number>[] }>()
const model = defineModel<number[]>({ required: true })
</script>

<template>
  <div class="flex flex-wrap gap-2">
    <label
      v-for="option in options"
      :key="option.value"
      class="flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-sm font-normal"
      :class="model.includes(option.value) ? 'border-accent bg-tint text-brand' : 'border-line'"
    >
      <input v-model="model" type="checkbox" class="check" :value="option.value">
      {{ option.label }}
    </label>
  </div>
</template>
