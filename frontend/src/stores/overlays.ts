/**
 * Short messages (toasts) and the "are you sure?" question, shown by `OverlayHost.vue` in
 * `App.vue`. Views use them through `useFeedback()` (lib/feedback.ts) and `useConfirm()`
 * (lib/confirm.ts).
 *
 * `dialogs`: the open modal dialogs, topmost last. A modal `<dialog>` is in the browser's top
 * layer and makes the rest of the page inert, so the toasts are moved into the topmost one to
 * stay visible and clickable.
 */
import { defineStore } from 'pinia'
import { ref, shallowRef } from 'vue'

export interface Toast {
  id: number
  severity: 'success' | 'error'
  text: string
}

export interface Question {
  message: string
  accept: () => unknown
}

export const useOverlayStore = defineStore('overlays', () => {
  const toasts = ref<Toast[]>([])
  const question = shallowRef<Question | null>(null)
  const dialogs = shallowRef<HTMLDialogElement[]>([])
  let next = 0

  function toast(severity: Toast['severity'], text: string, life: number): void {
    const id = ++next
    toasts.value.push({ id, severity, text })
    window.setTimeout(() => dismiss(id), life)
  }

  function dismiss(id: number): void {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  function ask(value: Question): void {
    question.value = value
  }

  /** Close the question; `accepted`: run its action. */
  function answer(accepted: boolean): void {
    const asked = question.value
    question.value = null
    if (accepted && asked) void asked.accept()
  }

  function opened(dialog: HTMLDialogElement): void {
    dialogs.value = [...dialogs.value.filter((d) => d !== dialog), dialog]
  }

  function closed(dialog: HTMLDialogElement): void {
    dialogs.value = dialogs.value.filter((d) => d !== dialog)
  }

  return { toasts, question, dialogs, toast, dismiss, ask, answer, opened, closed }
})
