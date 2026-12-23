<script setup lang="ts">
/** A message inside a page or a form. */
import { CircleAlert, CircleCheck, Info, TriangleAlert } from '@lucide/vue'

withDefaults(defineProps<{ severity?: 'info' | 'success' | 'warn' | 'error' }>(), { severity: 'info' })

const STYLES = {
  info: ['border-line bg-canvas text-ink', Info],
  success: ['border-ok/40 bg-ok-tint text-ink', CircleCheck],
  warn: ['border-warn/40 bg-warn-tint text-ink', TriangleAlert],
  error: ['border-alert/40 bg-alert-tint text-ink', CircleAlert],
} as const
</script>

<template>
  <div
    class="flex items-start gap-2 rounded-lg border px-3 py-2.5 text-sm"
    :class="STYLES[severity][0]"
    :role="severity === 'error' ? 'alert' : 'status'"
  >
    <component
      :is="STYLES[severity][1]"
      class="mt-0.5 size-4 shrink-0"
      :class="{ 'text-warn': severity === 'warn', 'text-alert': severity === 'error', 'text-ok': severity === 'success', 'text-accent': severity === 'info' }"
      aria-hidden="true"
    />
    <div class="min-w-0">
      <slot />
    </div>
  </div>
</template>
