<script setup lang="ts">
/** How to put the app on this device (stage 15): the button of the browser where there is one, the
 *  steps by hand, and how to log in there. On `/install` and in the menu of the app. */
import { Download, EllipsisVertical, Globe, Share, SquarePlus } from '@lucide/vue'
import { computed, ref, type Component } from 'vue'
import { useI18n } from 'vue-i18n'

import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import { canInstall, deviceOf, install, isInstalledApp, justInstalled, type Device } from '@/lib/install'

const ICON = `${import.meta.env.BASE_URL}icon-192.png`

const { t } = useI18n()
const device = ref<Device>(deviceOf())
const devices = computed(() => [
  { value: 'android' as const, label: t('install.android') },
  { value: 'ios' as const, label: t('install.ios') },
  { value: 'computer' as const, label: t('install.computer') },
])
const site = window.location.host
const steps = computed<{ icon: Component; text: string }[]>(() => {
  if (device.value === 'android') {
    return [
      { icon: Globe, text: t('install.openChrome', { site }) },
      { icon: EllipsisVertical, text: t('install.androidMenu') },
      { icon: Download, text: t('install.androidAdd') },
    ]
  }
  if (device.value === 'ios') {
    return [
      { icon: Globe, text: t('install.openSafari', { site }) },
      { icon: Share, text: t('install.iosShare') },
      { icon: SquarePlus, text: t('install.iosAdd') },
    ]
  }
  return [
    { icon: Globe, text: t('install.openChromeOrEdge', { site }) },
    { icon: Download, text: t('install.computerAdd') },
  ]
})
</script>

<template>
  <UiAlert v-if="isInstalledApp || justInstalled" severity="success" class="mb-6">
    {{ t(justInstalled ? 'install.done' : 'install.already') }}
  </UiAlert>
  <div class="flex items-center gap-4">
    <img :src="ICON" alt="" width="64" height="64" class="size-16 shrink-0">
    <p class="text-pretty text-muted">
      {{ t('install.intro') }}
    </p>
  </div>
  <UiButton v-if="canInstall" class="mt-6 w-full" @click="install">
    {{ t('install.button') }}
  </UiButton>
  <UiSegmented v-model="device" :options="devices" :label="t('install.device')" class="mt-6" />
  <ol class="mt-5 flex flex-col gap-4 text-sm">
    <li v-for="step in steps" :key="step.text" class="flex gap-3">
      <component :is="step.icon" class="mt-0.5 size-5 shrink-0 text-accent" aria-hidden="true" />
      <span class="text-pretty">{{ step.text }}</span>
    </li>
  </ol>
  <p v-if="device === 'computer'" class="mt-4 text-sm text-pretty text-muted">
    {{ t('install.mac') }}
  </p>
  <h2 class="mt-7 font-semibold text-brand">
    {{ t('install.logIn') }}
  </h2>
  <p class="mt-1.5 text-sm text-pretty">
    {{ t('install.logInHow') }}
  </p>
</template>
