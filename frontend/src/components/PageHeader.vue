<script setup lang="ts">
/** The header of a page (L3 of stage 11): the title, a line about the page and the actions on
 *  the right, over a faint landscape on wide screens. */
import { art } from '@/lib/art'
defineProps<{ title: string; description?: string }>()
</script>

<template>
  <header class="relative overflow-hidden rounded-2xl border border-line bg-surface px-5 py-4 shadow-soft sm:px-6 sm:py-5">
    <img
      :src="art('hills')"
      alt=""
      aria-hidden="true"
      loading="lazy"
      class="pointer-events-none absolute inset-y-0 right-0 hidden h-full w-3/5 object-cover object-bottom opacity-35 [mask-image:linear-gradient(to_left,black_30%,transparent)] md:block"
    >
    <div class="relative flex flex-wrap items-center gap-3">
      <div class="mr-auto min-w-0">
        <h1 class="text-xl font-semibold tracking-tight text-forest sm:text-2xl">
          {{ title }}
        </h1>
        <p v-if="description" class="mt-1 max-w-2xl text-sm text-muted">
          {{ description }}
        </p>
      </div>
      <div v-if="$slots.default" class="flex flex-wrap items-center gap-2">
        <slot />
      </div>
    </div>
  </header>
</template>
