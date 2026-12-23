<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import { room } from '@/lib/rooms'

const { t } = useI18n()
</script>

<template>
  <section class="card mx-auto mt-10 max-w-lg overflow-hidden pb-8 text-center">
    <img :src="room('hall')" alt="" width="960" height="420" class="quarter-br h-52 w-full object-cover">
    <h1 class="mt-6 px-8 text-xl font-bold text-brand">
      {{ t('notFound.title') }}
    </h1>
    <RouterLink :to="{ name: 'home' }" class="mt-4 inline-block font-medium text-accent hover:underline">
      {{ t('notFound.home') }}
    </RouterLink>
  </section>
</template>
