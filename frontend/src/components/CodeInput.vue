<script setup lang="ts">
/** The 8 digits from a mail (typed with or without the space). The model has the digits only. */
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

const model = defineModel<string>({ required: true })

const { t } = useI18n()
const text = ref(model.value)
/** `text` keeps what was typed: a rewritten field would move the cursor. */
const typed = computed({
  get: () => text.value,
  set: (value) => {
    text.value = value
    model.value = value.replace(/\D/g, '')
  },
})
</script>

<template>
  <input
    v-model="typed"
    class="field text-xl tracking-widest tabular-nums sm:text-xl"
    inputmode="numeric"
    autocomplete="one-time-code"
    pattern="\s*(\d\s*){8}"
    :title="t('auth.codeFormat')"
    required
  >
</template>
