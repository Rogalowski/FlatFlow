<script setup lang="ts">
/**
 * A button of the design system. `variant`: primary (filled), outline, ghost (text only),
 * danger (text in red). `icon`: a square button with only an icon (give it an `aria-label`).
 */
import { LoaderCircle } from '@lucide/vue'

withDefaults(
  defineProps<{
    variant?: 'primary' | 'outline' | 'ghost' | 'danger'
    size?: 'md' | 'sm'
    icon?: boolean
    loading?: boolean
    disabled?: boolean
    type?: 'button' | 'submit'
  }>(),
  { variant: 'primary', size: 'md', icon: false, loading: false, disabled: false, type: 'button' },
)

const VARIANTS = {
  primary: 'bg-brand text-on-fill hover:bg-accent',
  outline: 'border border-line bg-surface text-ink hover:border-accent hover:text-brand',
  ghost: 'text-brand hover:bg-tint',
  danger: 'text-alert hover:bg-alert-tint',
}
</script>

<template>
  <button
    :type="type"
    :disabled="disabled || loading"
    class="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-lg font-medium whitespace-nowrap transition-colors focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1 focus-visible:ring-offset-surface focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-60"
    :class="[
      VARIANTS[variant],
      icon ? (size === 'sm' ? 'size-8' : 'size-9') : size === 'sm' ? 'px-2.5 py-1.5 text-xs' : 'px-4 py-2 text-sm',
    ]"
  >
    <LoaderCircle v-if="loading" class="size-4 animate-spin" aria-hidden="true" />
    <slot />
  </button>
</template>
