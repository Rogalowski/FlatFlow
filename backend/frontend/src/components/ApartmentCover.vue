<script setup lang="ts">
import CoverArt from '@/components/CoverArt.vue'
import type { Apartment } from '@/stores/apartment'

defineProps<{ apartment: Apartment }>()
</script>

<template>
  <div class="card relative h-36 overflow-hidden sm:h-44">
    <img
      v-if="apartment.cover_image_url"
      :src="apartment.cover_image_url"
      alt=""
      class="size-full object-cover"
    >
    <CoverArt v-else :theme="apartment.theme_preset" />
    <div class="absolute inset-x-0 bottom-0 bg-gradient-to-t from-forest/85 to-transparent px-5 pt-10 pb-4 text-white">
      <h1 class="text-xl font-semibold sm:text-2xl">
        {{ apartment.name }}
      </h1>
      <p v-if="apartment.address" class="text-sm text-white/85">
        {{ apartment.address }}
      </p>
    </div>
  </div>
</template>
