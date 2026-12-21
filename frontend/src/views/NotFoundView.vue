<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <section class="card mx-auto mt-10 max-w-lg p-8 text-center">
    <h1 class="text-lg font-semibold text-forest">
      {{ t('notFound.title') }}
    </h1>
    <RouterLink :to="{ name: 'home' }" class="mt-4 inline-block font-medium text-sage hover:underline">
      {{ t('notFound.home') }}
    </RouterLink>
  </section>
</template>
