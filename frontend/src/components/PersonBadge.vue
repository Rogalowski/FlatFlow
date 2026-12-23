<script setup lang="ts">
withDefaults(
  defineProps<{
    name: string
    color?: string | null
    bold?: boolean
  }>(),
  {
    color: '#29754C',
    bold: false,
  },
)
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-1.5" :class="bold ? 'font-semibold' : ''">
    <span
      class="size-3 shrink-0 rounded-full ring-1 ring-ink/25"
      aria-hidden="true"
      :style="{ backgroundColor: color || '#29754C' }"
    />
    <span class="truncate">{{ name }}</span>
  </span>
</template>
