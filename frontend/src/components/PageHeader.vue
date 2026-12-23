<script setup lang="ts">
/** The header of a page: the title, a line about the page, its actions, and the photo of the room
 *  the section stands for (K2 of stage 12), cut to the quarter of the logo. */
import { room, type Room } from '@/lib/rooms'

defineProps<{ title: string; description?: string; photo: Room }>()
</script>

<template>
  <header class="relative overflow-hidden rounded-2xl border border-line bg-surface">
    <img
      :src="room(photo)"
      alt=""
      width="960"
      height="420"
      class="quarter-bl pointer-events-none absolute top-0 right-0 size-24 object-cover md:h-full md:w-[42%]"
    >
    <div class="relative flex flex-col gap-4 p-5 sm:p-6 md:min-h-40 md:pr-[46%]">
      <div class="pr-20 md:pr-0">
        <h1 class="text-2xl font-extrabold tracking-tight text-balance text-brand sm:text-3xl">
          {{ title }}
        </h1>
        <p v-if="description" class="mt-1.5 text-sm text-pretty text-muted">
          {{ description }}
        </p>
      </div>
      <div v-if="$slots.default" class="mt-auto flex flex-wrap items-center gap-2">
        <slot />
      </div>
    </div>
  </header>
</template>
