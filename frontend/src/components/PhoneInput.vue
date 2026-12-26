<script setup lang="ts">
/**
 * A phone number with the Polish prefix already typed in; a foreign one replaces it. Emits the
 * number the way the API keeps it (`"+48600100200"`), or `""` while there is only the prefix. A
 * wrong number is named at the field: the API answers only "Check the fields".
 */
import { computed, ref, watch, watchEffect } from 'vue'
import { useI18n } from 'vue-i18n'

const PREFIX = '+48'
/** As the API, but a Polish number has its 9 digits: with the prefix there, 6 would pass. */
const VALID = /^\+(48\d{9}|(?!48)[1-9]\d{7,14})$/

const props = defineProps<{ required?: boolean }>()
const model = defineModel<string>({ required: true })

const { t } = useI18n()
const input = ref<HTMLInputElement | null>(null)
const text = ref(shown(model.value))

function shown(phone: string): string {
  return phone || `${PREFIX} `
}

function parse(typed: string): string {
  const compact = typed
    .replace(/[^\p{L}\d+]/gu, '') // a pasted number may have invisible marks; "abc" stays a mistake
    .replace(/^(\+48)+(?=\+|00[1-9])/, '') // a whole number pasted after the prefix
    .replace(/^00/, '+')
  if (PREFIX.startsWith(compact)) return ''
  // Without the prefix: autofill of a browser, or a number pasted over it
  return /^(48)?[1-9]\d{8}$/.test(compact) ? PREFIX + compact.slice(-9) : compact
}

const phone = computed(() => parse(text.value))
const problem = computed(() => {
  if (!phone.value) return props.required ? t('auth.phoneInvalid') : ''
  return VALID.test(phone.value) ? '' : t('auth.phoneInvalid')
})

watch(model, (value) => {
  if (value !== phone.value) text.value = shown(value)
})
watchEffect(() => input.value?.setCustomValidity(problem.value), { flush: 'post' })

function update(event: Event) {
  text.value = (event.target as HTMLInputElement).value
  model.value = phone.value
}

/** Leaving the field: the number as it will be saved, or the prefix again. */
function tidy() {
  text.value = shown(phone.value)
}
</script>

<template>
  <input
    ref="input"
    :value="text"
    type="tel"
    maxlength="30"
    :placeholder="t('auth.phoneHint')"
    :required="required"
    class="field"
    @input="update"
    @change="tidy"
  >
</template>
