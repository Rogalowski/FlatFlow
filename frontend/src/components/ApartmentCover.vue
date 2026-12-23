<script setup lang="ts">
/** The top of the dashboard: the photo of the flat, a greeting and the date on a plate cut into the
 *  corner. The text stands on the plate, not on the photo: readable over any picture an owner
 *  uploads. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import CoverArt from '@/components/CoverArt.vue'
import { isLocale } from '@/i18n'
import { longDay, today } from '@/lib/format'
import type { Apartment } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

defineProps<{ apartment: Apartment }>()
const { t, locale } = useI18n()
const session = useSessionStore()
const date = computed(() => longDay(today(), isLocale(locale.value) ? locale.value : 'pl'))
</script>

<template>
  <div class="relative h-44 overflow-hidden rounded-t-2xl rounded-br-2xl sm:h-56">
    <img
      v-if="apartment.cover_image_url"
      :src="apartment.cover_image_url"
      alt=""
      class="size-full object-cover"
    >
    <CoverArt v-else :theme="apartment.theme_preset" />
    <div class="quarter-tr absolute bottom-0 left-0 max-w-[92%] bg-canvas pt-4 pr-16 sm:pt-5 sm:pr-24">
      <h1 class="text-2xl font-extrabold tracking-tight text-balance text-brand sm:text-4xl">
        {{ t('dashboard.hello', { name: session.me?.display_name }) }}
      </h1>
      <p class="mt-0.5 text-sm text-muted first-letter:uppercase">
        {{ date }}, {{ apartment.name }}
      </p>
    </div>
  </div>
</template>
