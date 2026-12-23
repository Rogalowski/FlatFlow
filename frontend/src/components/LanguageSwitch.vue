<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import { LOCALES, type Locale } from '@/i18n'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()

async function choose(value: Locale) {
  try {
    await session.setLanguage(value)
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <div
    class="inline-flex rounded-lg border border-line bg-surface p-0.5 text-xs font-semibold"
    role="group"
    :aria-label="t('language.label')"
  >
    <button
      v-for="value in LOCALES"
      :key="value"
      type="button"
      class="rounded-md px-2 py-1 transition-colors"
      :class="value === locale ? 'bg-brand text-on-fill' : 'text-muted hover:text-ink'"
      :aria-pressed="value === locale"
      @click="choose(value)"
    >
      {{ t(`language.${value}`) }}
    </button>
  </div>
</template>
