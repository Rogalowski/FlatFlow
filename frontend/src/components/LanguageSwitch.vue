<script setup lang="ts">
/** The language of the app and of the messages to this person. `compact`: below `md` a short button
 *  with a menu, because the top bar needs the room for the names of the apartment and the person. */
import { ChevronDown } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import { LOCALES, type Locale } from '@/i18n'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

defineProps<{ compact?: boolean }>()
const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()

const items = computed<MenuItem[]>(() =>
  LOCALES.map((value) => ({ label: t(`language.name.${value}`), current: value === locale.value, command: () => void choose(value) })),
)

async function choose(value: Locale) {
  try {
    await session.setLanguage(value)
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <UiMenu v-if="compact" :items="items" class="md:hidden">
    <template #trigger="{ toggle, open }">
      <button
        type="button"
        class="flex h-9 items-center gap-0.5 rounded-lg border border-line bg-surface pr-1.5 pl-2 text-xs font-semibold text-ink transition-colors hover:bg-canvas"
        :aria-expanded="open"
        @click="toggle"
      >
        <span class="sr-only">{{ t('language.label') }}:</span>
        {{ t(`language.${locale}`) }}
        <ChevronDown class="size-3.5 shrink-0 text-muted" aria-hidden="true" />
      </button>
    </template>
  </UiMenu>
  <div
    :class="compact ? 'hidden md:inline-flex' : 'inline-flex'"
    class="rounded-lg border border-line bg-surface p-0.5 text-xs font-semibold"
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
