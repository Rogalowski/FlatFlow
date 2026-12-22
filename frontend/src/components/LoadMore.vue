<script setup lang="ts">
/**
 * The end of a paged list: asks for the next page when it scrolls into view, or on the button
 * (keyboard, no IntersectionObserver). After an error only the button loads again.
 */
import { nextTick, onBeforeUnmount, onMounted, useTemplateRef, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import UiButton from '@/components/ui/UiButton.vue'

const props = defineProps<{ loading: boolean; finished: boolean; failed?: boolean }>()
const emit = defineEmits<{ more: [] }>()
const { t } = useI18n()
const sentinel = useTemplateRef<HTMLElement>('sentinel')
let observer: IntersectionObserver | null = null

/** Observing again reports the current state: still in view after a page = the next one. */
function observe(): void {
  if (!observer || !sentinel.value) return
  observer.unobserve(sentinel.value)
  observer.observe(sentinel.value)
}

onMounted(() => {
  if (typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((e) => e.isIntersecting) && !props.loading && !props.finished && !props.failed) emit('more')
    },
    { rootMargin: '200px' },
  )
  observe()
})

watch(
  () => props.loading,
  (now) => {
    if (!now) void nextTick(observe)
  },
)

onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div ref="sentinel" class="flex justify-center py-3">
    <UiButton v-if="!finished" variant="ghost" size="sm" :loading="loading" @click="emit('more')">
      {{ failed ? t('common.retry') : t('common.showMore') }}
    </UiButton>
  </div>
</template>
