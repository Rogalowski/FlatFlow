<script setup lang="ts">
/** The top of the dashboard: the photo of the flat with its name on a plate cut into the corner.
 *  The text stands on the plate, not on the photo: readable over any picture an owner uploads. */
import CoverArt from '@/components/CoverArt.vue'
import type { Apartment } from '@/stores/apartment'

defineProps<{ apartment: Apartment }>()
</script>

<template>
  <div class="relative h-48 overflow-hidden rounded-t-2xl rounded-br-2xl sm:h-64">
    <img
      v-if="apartment.cover_image_url"
      :src="apartment.cover_image_url"
      alt=""
      class="size-full object-cover"
    >
    <CoverArt v-else :theme="apartment.theme_preset" />
    <div class="quarter-tr absolute bottom-0 left-0 max-w-[92%] bg-canvas pt-4 pr-16 sm:pt-5 sm:pr-24">
      <h1 class="text-2xl font-bold tracking-tight text-balance text-forest sm:text-4xl">
        {{ apartment.name }}
      </h1>
      <p v-if="apartment.address" class="mt-0.5 text-sm text-muted">
        {{ apartment.address }}
      </p>
    </div>
  </div>
</template>
