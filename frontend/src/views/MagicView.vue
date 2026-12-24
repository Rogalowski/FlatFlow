<script setup lang="ts">
import { LoaderCircle } from '@lucide/vue'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { ApiFailure, api, call } from '@/api/client'
import PublicCard from '@/components/PublicCard.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import { applyLocale, isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const failed = ref('')

onMounted(async () => {
  const token = route.query.token
  if (typeof token !== 'string' || !token) {
    failed.value = t('auth.verifyFailed')
    return
  }
  try {
    session.me = await call(api.POST('/api/auth/verify-token/', { body: { token } }))
    if (isLocale(session.me.preferred_language)) applyLocale(session.me.preferred_language)
    await router.replace({ name: 'home' })
  } catch (error) {
    // 400 and 422 are about the link; after the others (access cut off, too many requests, no network) it may still work
    const badLink = error instanceof ApiFailure && [400, 422].includes(error.status)
    failed.value = badLink ? t('auth.verifyFailed') : errorMessage(error)
  }
})
</script>

<template>
  <PublicCard>
    <h1 class="sr-only">
      {{ t('auth.logIn') }}
    </h1>
    <div v-if="!failed" class="flex items-center gap-3 text-muted">
      <LoaderCircle class="size-6 animate-spin text-accent" aria-hidden="true" />
      {{ t('auth.verifying') }}
    </div>
    <template v-else>
      <UiAlert severity="error">
        {{ failed }}
      </UiAlert>
      <RouterLink :to="{ name: 'login' }" class="mt-4 inline-block font-medium text-accent hover:underline">
        {{ t('auth.logIn') }}
      </RouterLink>
    </template>
  </PublicCard>
</template>
