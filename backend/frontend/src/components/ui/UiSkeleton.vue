<script setup lang="ts">
/** A grey placeholder while data loads; `height` / `width` as CSS lengths. */
withDefaults(defineProps<{ height?: string; width?: string }>(), { height: '1rem', width: '100%' })
</script>

<template>
  <div class="animate-pulse rounded-lg bg-line/70" :style="{ height, width }" aria-hidden="true" />
</template>
