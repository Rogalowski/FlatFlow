<script setup lang="ts" generic="T">
/**
 * The native `<select>` (keyboard, phone pickers and accessibility from the browser).
 * `placeholder`: an empty first choice with the value `null`; `clearable: false` shows it while
 * nothing is chosen but does not let the user go back to it. With `required` give no
 * `placeholder`: the browser does not treat the null option as empty.
 */
export interface Option<V> {
  value: V
  label: string
}

withDefaults(
  defineProps<{ options: Option<T>[]; placeholder?: string; clearable?: boolean; disabled?: boolean; required?: boolean }>(),
  { placeholder: undefined, clearable: true, disabled: false, required: false },
)
const model = defineModel<T | null>({ required: true })
</script>

<template>
  <select v-model="model" class="field" :disabled="disabled" :required="required">
    <option v-if="placeholder !== undefined" :value="null" :disabled="!clearable">
      {{ placeholder }}
    </option>
    <option v-for="option in options" :key="String(option.value)" :value="option.value">
      {{ option.label }}
    </option>
  </select>
</template>
