<script setup lang="ts">
/** A coloured status label: payment, duty or maintenance state, translated under `status.*`. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ status: string }>()
const { t } = useI18n()

const TONES: Record<string, string> = {
  PAID: 'bg-ok-tint text-ok',
  DONE: 'bg-ok-tint text-ok',
  OK: 'bg-ok-tint text-ok',
  PUBLISHED: 'bg-ok-tint text-ok',
  ACCEPTED: 'bg-ok-tint text-ok',
  PARTIAL: 'bg-warn-tint text-warn',
  DUE_SOON: 'bg-warn-tint text-warn',
  PENDING: 'bg-warn-tint text-warn',
  DRAFT: 'bg-canvas text-muted',
  CLOSED: 'bg-canvas text-muted',
  SKIPPED: 'bg-canvas text-muted',
  NO_SCHEDULE: 'bg-canvas text-muted',
  CANCELLED: 'bg-canvas text-muted',
  REJECTED: 'bg-alert-tint text-alert',
  UNPAID: 'bg-alert-tint text-alert',
  OVERDUE: 'bg-alert-tint text-alert',
}

const tone = computed(() => TONES[props.status] ?? 'bg-canvas text-muted')
</script>

<template>
  <span class="inline-flex shrink-0 items-center rounded-full px-2 py-0.5 text-xs font-semibold whitespace-nowrap" :class="tone">
    {{ t(`status.${status}`) }}
  </span>
</template>
