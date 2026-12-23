<script setup lang="ts">
/** On every page of the public demo (stage 14): until when it is there, and the way out. */
import { FlaskConical } from '@lucide/vue'
import { useI18n } from 'vue-i18n'

import UiButton from '@/components/ui/UiButton.vue'
import { moment } from '@/lib/format'

defineProps<{ until: string }>()
defineEmits<{ end: [] }>()

const { t } = useI18n()
</script>

<template>
  <aside class="mb-4 flex items-center gap-3 rounded-lg bg-tint px-4 py-2.5 text-sm" :aria-label="t('demo.label')">
    <FlaskConical class="hidden size-5 shrink-0 text-accent sm:block" aria-hidden="true" />
    <p class="mr-auto text-pretty">
      <strong class="font-semibold text-brand">{{ t('demo.until', { when: moment(until) }) }}</strong>
      {{ t('demo.safe') }}
    </p>
    <UiButton size="sm" variant="outline" @click="$emit('end')">
      {{ t('demo.end') }}
    </UiButton>
  </aside>
</template>
