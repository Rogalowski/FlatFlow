<script setup lang="ts">
/**
 * A decimal field that keeps the value as a string (amounts never pass through a float, F4).
 * Accepts a comma or a dot; emits `"12.5"`, or `""` when empty.
 */
import { computed } from 'vue'

const props = withDefaults(defineProps<{ scale?: number; signed?: boolean; placeholder?: string; required?: boolean; disabled?: boolean }>(), {
  scale: 2,
  signed: false,
  placeholder: undefined,
  required: false,
  disabled: false,
})
const model = defineModel<string>({ required: true })

const pattern = computed(() => `${props.signed ? '-?' : ''}\\d+([.,]\\d{1,${props.scale}})?`)

function update(event: Event) {
  model.value = (event.target as HTMLInputElement).value.trim().replace(',', '.')
}
</script>

<template>
  <input
    :value="model"
    inputmode="decimal"
    :pattern="pattern"
    :placeholder="placeholder"
    :required="required"
    :disabled="disabled"
    autocomplete="off"
    class="field num"
    @input="update"
  >
</template>
