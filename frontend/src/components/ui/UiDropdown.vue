<script setup lang="ts">
/**
 * A panel that opens under (or, with `up`, above) its trigger and closes on a click outside,
 * Esc or `close()`. Closing gives the focus back to the trigger. Slots: `trigger`
 * ({ toggle, open }) and the panel content ({ close }). `sheet`: on a phone (< sm) the panel
 * spans the screen under the top bar instead of hanging off the trigger (it could not fit). With
 * `up` it stands above the whole bar of its trigger, from `sm` at the right end of it: the bar is
 * the positioned parent then.
 */
import { nextTick, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'

withDefaults(defineProps<{ align?: 'left' | 'right'; up?: boolean; sheet?: boolean }>(), {
  align: 'right',
  up: false,
  sheet: false,
})
const emit = defineEmits<{ open: [] }>()

const open = ref(false)
const root = useTemplateRef<HTMLElement>('root')

function toggle() {
  open.value = !open.value
}

/** `refocus`: back to the trigger (keyboard users keep their place). */
function close(refocus = true) {
  if (!open.value) return
  open.value = false
  if (refocus) void nextTick(() => root.value?.querySelector<HTMLElement>('button, [href]')?.focus())
}

function outside(event: Event) {
  if (root.value && !root.value.contains(event.target as Node)) close(false)
}

function escape(event: KeyboardEvent) {
  if (event.key === 'Escape') close()
}

function listen(on: boolean) {
  const method = on ? 'addEventListener' : 'removeEventListener'
  document[method]('pointerdown', outside)
  document[method]('keydown', escape as EventListener)
}

watch(open, (value) => {
  if (value) emit('open')
  listen(value)
})
onBeforeUnmount(() => listen(false))

defineExpose({ close })
</script>

<template>
  <div ref="root" :class="sheet && up ? '' : 'relative'">
    <slot name="trigger" :toggle="toggle" :open="open" />
    <div
      v-if="open"
      class="absolute z-30 min-w-48 rounded-xl border border-line bg-surface p-1 shadow-lg"
      :class="sheet && up ? 'right-3 bottom-full mb-2 max-h-[calc(100dvh-6rem)] overflow-y-auto max-sm:left-3 sm:w-96' : [
        align === 'right' ? 'right-0' : 'left-0',
        up ? 'bottom-full mb-2' : 'top-full mt-2',
        sheet ? 'max-sm:fixed max-sm:inset-x-3 max-sm:top-14 max-sm:mt-0' : '',
      ]"
    >
      <slot :close="close" />
    </div>
  </div>
</template>
