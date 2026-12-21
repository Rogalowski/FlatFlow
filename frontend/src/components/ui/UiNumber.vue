<script setup lang="ts">
/** A whole number (days, weeks, order); empty is `null`. Not for amounts: `DecimalInput`. */
defineProps<{ min?: number; max?: number; required?: boolean; placeholder?: string }>()
const model = defineModel<number | null>({ required: true })

function update(event: Event) {
  const text = (event.target as HTMLInputElement).value
  model.value = text === '' ? null : Math.trunc(Number(text))
}
</script>

<template>
  <input
    type="number"
    inputmode="numeric"
    step="1"
    class="field num"
    :value="model ?? ''"
    :min="min"
    :max="max"
    :required="required"
    :placeholder="placeholder"
    @input="update"
  >
</template>
