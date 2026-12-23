<script setup lang="ts">
import { Check, Copy } from '@lucide/vue'
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useFeedback } from '@/lib/feedback'

const props = defineProps<{ label: string; value: string; copyValue?: string }>()
const { t } = useI18n()
const feedback = useFeedback()
const copied = ref(false)

async function copy() {
  try {
    // Needs a secure page (https or localhost) and the user's permission
    await navigator.clipboard.writeText(props.copyValue ?? props.value)
  } catch {
    feedback.fail(t('common.copyFailed'))
    return
  }
  copied.value = true
  window.setTimeout(() => (copied.value = false), 1500)
}
</script>

<template>
  <div class="flex items-center justify-between gap-3 py-1.5">
    <div class="min-w-0">
      <p class="text-xs text-muted">
        {{ label }}
      </p>
      <p class="num truncate font-medium select-all">
        {{ value }}
      </p>
    </div>
    <button
      type="button"
      class="flex shrink-0 items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-accent hover:bg-tint"
      @click="copy"
    >
      <Check v-if="copied" class="size-4" />
      <Copy v-else class="size-4" />
      {{ copied ? t('common.copied') : t('common.copy') }}
    </button>
  </div>
</template>
