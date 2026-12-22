<script setup lang="ts">
/** The three stock covers of an apartment (`Apartment.Theme`): photos of living rooms. */
import { computed } from 'vue'

import { room, type Room } from '@/lib/rooms'

const props = defineProps<{ theme: string }>()

const COVERS: Record<string, Room> = {
  MODERN_TOWER: 'cover-modern',
  FOREST_HOUSE: 'cover-green',
  LOFT: 'cover-loft',
}
const cover = computed(() => room(COVERS[props.theme] ?? 'cover-modern'))
</script>

<template>
  <img :src="cover" alt="" class="size-full object-cover">
</template>
