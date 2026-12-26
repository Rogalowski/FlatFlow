<script setup lang="ts">
/** The frame of the pages without a session (login, sign-up, magic link, account deletion): the
 *  form on the right and, from `lg`, a room and what the app does on the left; on a phone the
 *  room is a strip above the form. Under the form the links to the public home page and the
 *  privacy policy (server pages: plain links), and how to install the app. */
import { Check } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import AppCredits from '@/components/AppCredits.vue'
import BrandMark from '@/components/BrandMark.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'
import { isInstalledApp } from '@/lib/install'
import { room } from '@/lib/rooms'

const { t, locale } = useI18n()
const english = computed(() => locale.value === 'en')
const points = computed(() => [t('auth.point1'), t('auth.point2'), t('auth.point3')])
</script>

<template>
  <main class="flex min-h-dvh flex-col bg-surface lg:grid lg:grid-cols-[1.1fr_1fr]">
    <aside class="flex flex-col bg-canvas">
      <img
        :src="room('welcome')"
        alt=""
        width="1280"
        height="853"
        class="quarter-br h-44 w-full object-cover object-[50%_62%] sm:h-60 lg:h-auto lg:min-h-0 lg:flex-1 lg:basis-0"
      >
      <div class="hidden p-10 lg:block xl:p-14">
        <p class="max-w-lg text-3xl leading-tight font-extrabold tracking-tight text-balance text-brand xl:text-4xl">
          {{ t('auth.panelTitle') }}
        </p>
        <ul class="mt-6 flex max-w-lg flex-col gap-2.5 text-ink/80">
          <li v-for="point in points" :key="point" class="flex gap-3">
            <Check class="mt-0.5 size-5 shrink-0 text-ok" aria-hidden="true" />
            {{ point }}
          </li>
        </ul>
      </div>
    </aside>
    <div class="flex flex-1 flex-col px-5 py-8 sm:px-10 lg:py-10">
      <div class="mx-auto flex w-full max-w-sm items-center justify-between gap-4">
        <BrandMark />
        <LanguageSwitch />
      </div>
      <div class="mx-auto my-auto w-full max-w-sm py-10">
        <slot />
      </div>
      <nav class="mx-auto flex w-full max-w-sm flex-wrap justify-center gap-x-5 gap-y-2 text-sm text-muted">
        <a :href="english ? '/en/' : '/'" class="hover:text-brand hover:underline">{{ t('auth.about') }}</a>
        <a :href="english ? '/en/privacy' : '/prywatnosc'" class="hover:text-brand hover:underline">{{ t('auth.privacy') }}</a>
        <RouterLink v-if="!isInstalledApp" :to="{ name: 'install' }" class="hover:text-brand hover:underline">
          {{ t('install.title') }}
        </RouterLink>
      </nav>
      <AppCredits class="mx-auto mt-4 w-full max-w-sm" />
    </div>
  </main>
</template>
