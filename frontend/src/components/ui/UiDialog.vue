<script setup lang="ts">
/**
 * A modal on the native `<dialog>` (focus trap, Esc and the top layer come from the browser).
 * `side`: a panel along the right edge (the whole width on a phone). The content exists only
 * while the dialog is open, so every opening starts from fresh data. Put `autofocus` on the
 * field that should get the focus (else the first button of the dialog gets it).
 */
import { X } from '@lucide/vue'
import { nextTick, onBeforeUnmount, useId, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { useOverlayStore } from '@/stores/overlays'

withDefaults(defineProps<{ header?: string; side?: boolean; width?: 'sm' | 'md' | 'lg' }>(), {
  header: '',
  side: false,
  width: 'md',
})
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const overlays = useOverlayStore()
const title = useId()
const dialog = useTemplateRef<HTMLDialogElement>('dialog')
const WIDTHS = { sm: 'sm:w-[26rem]', md: 'sm:w-[32rem]', lg: 'sm:w-[44rem]' }

watch(
  visible,
  async (open) => {
    await nextTick()
    const el = dialog.value
    if (!el) return
    if (open && !el.open) {
      el.showModal()
      overlays.opened(el)
    }
    if (!open && el.open) {
      el.close()
      overlays.closed(el)
    }
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  if (dialog.value) overlays.closed(dialog.value)
})

/** A press on the backdrop: on the dialog element itself and outside its box. */
function onBackdrop(event: MouseEvent): boolean {
  const el = dialog.value
  if (!el || event.target !== el) return false
  const box = el.getBoundingClientRect()
  return event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom
}

// Both the press and the release must be on the backdrop: selecting text in a field and
// releasing the mouse outside the dialog must not close it
let pressedOnBackdrop = false
function press(event: PointerEvent) {
  pressedOnBackdrop = onBackdrop(event)
}
function release(event: MouseEvent) {
  if (pressedOnBackdrop && onBackdrop(event)) visible.value = false
  pressedOnBackdrop = false
}
</script>

<template>
  <dialog
    ref="dialog"
    :aria-labelledby="header ? title : undefined"
    class="max-w-none overflow-y-auto overscroll-contain border border-line bg-surface p-0 text-ink shadow-xl backdrop:bg-black/50"
    :class="side ? 'my-0 mr-0 ml-auto h-dvh max-h-dvh w-full rounded-none sm:w-[34rem]' : ['m-auto max-h-[92dvh] w-[calc(100vw-1.5rem)] rounded-xl', WIDTHS[width]]"
    @cancel.prevent="visible = false"
    @pointerdown="press"
    @click="release"
  >
    <template v-if="visible">
      <header class="sticky top-0 z-10 flex items-center gap-3 border-b border-line bg-surface px-5 py-3">
        <h2 :id="title" class="mr-auto font-semibold text-brand">
          {{ header }}
        </h2>
        <button
          type="button"
          class="rounded-md p-1 text-muted hover:bg-canvas hover:text-ink"
          :aria-label="t('common.close')"
          @click="visible = false"
        >
          <X class="size-5" />
        </button>
      </header>
      <div class="@container p-5">
        <slot />
      </div>
    </template>
  </dialog>
</template>
