<script setup lang="ts">
/**
 * Owner: which parts of the app a resident edits together with the owner (stage 13); nothing
 * picked = an ordinary resident. Only the parts the apartment uses; the settings are never here.
 */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import SectionIcon from '@/components/SectionIcon.vue'
import { MODULES } from '@/navigation'
import { useSessionStore, type Module } from '@/stores/session'

const manages = defineModel<Module[]>({ required: true })
const { t } = useI18n()
const session = useSessionStore()
const parts = computed(() => MODULES.filter((m) => session.uses(m.value)))

/** What the part lets them do; among flatmates the bills hold everybody's shares and payments. */
function hint(part: Module): string {
  return t(`settings.manages.${part === 'BILLING' && !session.isFamily ? 'BILLING_SHARED' : part}`)
}
</script>

<template>
  <fieldset class="flex flex-col gap-2">
    <legend class="mb-1 text-sm font-medium">
      {{ t('settings.manager') }}
    </legend>
    <p class="mb-1 text-sm text-muted">
      {{ t('settings.managerHint') }}
    </p>
    <label
      v-for="m in parts"
      :key="m.value"
      class="flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-3 py-2 text-sm"
      :class="manages.includes(m.value) ? 'border-accent bg-tint' : 'border-line'"
    >
      <input v-model="manages" type="checkbox" class="check" :value="m.value">
      <SectionIcon :icon="m.icon" :tone="m.tone" />
      <span>
        <span class="block font-medium">{{ t(`modules.${m.value}`) }}</span>
        <span class="block text-muted">{{ hint(m.value) }}</span>
      </span>
    </label>
  </fieldset>
</template>
