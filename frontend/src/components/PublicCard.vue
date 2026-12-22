<script setup lang="ts">
/** The frame of the pages without a session (login, sign-up, magic link, account deletion).
 *  From `lg` a landscape panel with what the app does beside the card (L4 of stage 11), on a
 *  phone a strip of hills above it; under the card the links to the public home page and the
 *  privacy policy (server pages: plain links). */
import { art } from '@/lib/art'
import { Check } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import BrandMark from '@/components/BrandMark.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'

const { t, locale } = useI18n()
const english = computed(() => locale.value === 'en')
const points = computed(() => [t('auth.point1'), t('auth.point2'), t('auth.point3')])
</script>

<template>
  <main class="grid min-h-dvh bg-canvas lg:grid-cols-2">
    <aside class="relative hidden overflow-hidden bg-forest lg:block">
      <img :src="art('mountains')" alt="" aria-hidden="true" loading="lazy" class="absolute inset-0 size-full object-cover object-bottom">
      <div class="absolute inset-0 bg-gradient-to-b from-forest via-forest/70 to-forest/0" />
      <div class="relative flex h-full flex-col p-10 xl:p-14">
        <BrandMark inverse />
        <p class="mt-14 max-w-md text-3xl leading-tight font-semibold tracking-tight text-white xl:text-4xl">
          {{ t('auth.panelTitle') }}
        </p>
        <ul class="mt-6 flex max-w-md flex-col gap-3 text-white/90">
          <li v-for="point in points" :key="point" class="flex gap-3">
            <Check class="mt-0.5 size-5 shrink-0 text-leaf" aria-hidden="true" />
            {{ point }}
          </li>
        </ul>
      </div>
    </aside>
    <div class="flex flex-col items-center justify-center gap-4 px-4 py-10">
      <img :src="art('hills')" alt="" aria-hidden="true" loading="lazy" class="h-24 w-full max-w-md rounded-2xl object-cover ring-1 ring-line lg:hidden">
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
      <nav class="flex gap-4 text-sm text-muted">
        <a :href="english ? '/en/' : '/'" class="hover:text-forest">{{ t('auth.about') }}</a>
        <a :href="english ? '/en/privacy' : '/prywatnosc'" class="hover:text-forest">{{ t('auth.privacy') }}</a>
      </nav>
    </div>
  </main>
</template>
