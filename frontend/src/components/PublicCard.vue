<script setup lang="ts">
import { useI18n } from 'vue-i18n'

import BrandMark from '@/components/BrandMark.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'

const { t } = useI18n()
</script>

<template>
  <main class="flex min-h-dvh items-center justify-center bg-canvas px-4 py-10">
    <div class="card w-full max-w-md p-6 sm:p-8">
      <div class="mb-6 flex items-start justify-between gap-4">
        <div>
          <BrandMark />
          <p class="mt-2 text-sm text-muted">
            {{ t('auth.tagline') }}
          </p>
        </div>
        <LanguageSwitch />
      </div>
      <slot />
    </div>
  </main>
</template>
