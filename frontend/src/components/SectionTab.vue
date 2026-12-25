<script setup lang="ts">
/** A section in the bottom bar of a phone and in the "More" menu above it: its icon over its name. */
import { useI18n } from 'vue-i18n'

import SectionIcon from '@/components/SectionIcon.vue'
import type { Section } from '@/navigation'
import { useSessionStore } from '@/stores/session'

defineProps<{ section: Section; active: boolean }>()
const { t } = useI18n()
const session = useSessionStore()
</script>

<template>
  <RouterLink
    :to="{ name: section.name, params: { apartmentId: session.apartmentId } }"
    class="flex flex-1 flex-col items-center gap-0.5 pt-1.5 pb-2 text-xs"
    :class="active ? 'font-semibold text-brand' : 'font-medium text-muted'"
  >
    <span v-if="active" class="grid h-8 w-12 place-items-center rounded-full bg-brand text-on-fill">
      <component :is="section.icon" class="size-5" />
    </span>
    <SectionIcon v-else :icon="section.icon" :tone="section.tone" />
    {{ t(`nav.${section.name}`) }}
  </RouterLink>
</template>
