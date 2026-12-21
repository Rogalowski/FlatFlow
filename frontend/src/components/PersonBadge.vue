<script setup lang="ts">
withDefaults(
  defineProps<{
    name: string
    color?: string | null
    bold?: boolean
  }>(),
  {
    color: '#1B4332',
    bold: false,
  },
)
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-1.5" :class="bold ? 'font-semibold' : ''">
    <span
      class="size-2.5 shrink-0 rounded-full ring-1 ring-black/10"
      aria-hidden="true"
      :style="{ backgroundColor: color || '#1B4332' }"
    />
    <span class="truncate">{{ name }}</span>
  </span>
</template>
