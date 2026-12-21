<script setup lang="ts">
/**
 * The toasts (top centre) and the confirmation dialog of the whole app. While a modal dialog is
 * open the toasts move into the topmost one (the rest of the page is inert under it).
 */
import { CircleAlert, CircleCheck, X } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useOverlayStore } from '@/stores/overlays'

const { t } = useI18n()
const overlays = useOverlayStore()
const asking = computed({
  get: () => overlays.question !== null,
  set: (open: boolean) => {
    if (!open) overlays.answer(false)
  },
})
const target = computed(() => overlays.dialogs.at(-1) ?? 'body')
</script>

<template>
  <Teleport :to="target">
    <div class="pointer-events-none fixed inset-x-0 top-3 z-50 flex flex-col items-center gap-2 px-3" aria-live="polite">
      <div
        v-for="toast in overlays.toasts"
        :key="toast.id"
        class="pointer-events-auto flex max-w-md items-start gap-2 rounded-xl border bg-surface px-4 py-3 text-sm shadow-lg"
        :class="toast.severity === 'error' ? 'border-alert/40' : 'border-sage/40'"
        :role="toast.severity === 'error' ? 'alert' : 'status'"
      >
        <CircleAlert v-if="toast.severity === 'error'" class="mt-0.5 size-4 shrink-0 text-alert" />
        <CircleCheck v-else class="mt-0.5 size-4 shrink-0 text-sage" />
        <span class="min-w-0">{{ toast.text }}</span>
        <button type="button" class="ml-2 text-muted hover:text-ink" :aria-label="t('common.close')" @click="overlays.dismiss(toast.id)">
          <X class="size-4" />
        </button>
      </div>
    </div>
  </Teleport>

  <UiDialog v-model:visible="asking" :header="t('common.confirmTitle')" width="sm">
    <p class="text-sm">
      {{ overlays.question?.message }}
    </p>
    <div class="mt-5 flex justify-end gap-2">
      <UiButton variant="outline" autofocus @click="overlays.answer(false)">
        {{ t('common.no') }}
      </UiButton>
      <UiButton @click="overlays.answer(true)">
        {{ t('common.yes') }}
      </UiButton>
    </div>
  </UiDialog>
</template>
