<script setup lang="ts">
import { watch } from 'vue'
import { useI18n } from 'vue-i18n'

import OverlayHost from '@/components/OverlayHost.vue'
import { setTitle } from '@/router'

// The tab title follows a language change (the route sets it on every navigation)
const { locale } = useI18n()
watch(locale, () => setTitle())
</script>

<template>
  <RouterView />
  <OverlayHost />
</template>
