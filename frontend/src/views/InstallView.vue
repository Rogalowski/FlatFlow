<script setup lang="ts">
/** `/install`, also without an account: the public pages link here (`?lang=` from the English one). */
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import InstallPanel from '@/components/InstallPanel.vue'
import PublicCard from '@/components/PublicCard.vue'
import { applyLocale, isLocale } from '@/i18n'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const session = useSessionStore()

if (isLocale(route.query.lang)) applyLocale(route.query.lang)
</script>

<template>
  <PublicCard>
    <h1 class="mb-6 text-3xl font-extrabold tracking-tight text-brand">
      {{ t('install.title') }}
    </h1>
    <InstallPanel />
    <RouterLink :to="{ name: session.me ? 'home' : 'login' }" class="mt-7 inline-block font-medium text-accent hover:underline">
      {{ t(session.me ? 'notFound.home' : 'auth.logIn') }}
    </RouterLink>
  </PublicCard>
</template>
