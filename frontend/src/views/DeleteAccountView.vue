<script setup lang="ts">
/**
 * The link from the deletion mail (`/auth/delete?token=`): one more "are you sure", then the
 * account is anonymized and the session ends (K6 of stage 7). Needs the same user logged in.
 */
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { ApiFailure, api, call } from '@/api/client'
import PublicCard from '@/components/PublicCard.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { errorMessage } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const session = useSessionStore()
const busy = ref(false)
const done = ref(false)
const problem = ref('')

async function remove() {
  const token = route.query.token
  if (typeof token !== 'string' || !token) {
    problem.value = t('auth.verifyFailed')
    return
  }
  busy.value = true
  problem.value = ''
  try {
    await call(api.POST('/api/auth/delete-account/', { body: { token } }))
    session.me = null
    done.value = true
  } catch (error) {
    problem.value = error instanceof ApiFailure && error.status === 401 ? t('account.deleteLogIn') : errorMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PublicCard>
    <h1 class="mb-4 text-3xl font-extrabold tracking-tight text-brand">
      {{ t('account.delete') }}
    </h1>
    <UiAlert v-if="done" severity="success">
      {{ t('account.deleted') }}
    </UiAlert>
    <template v-else>
      <p class="text-sm">
        {{ t('account.deleteFinal') }}
      </p>
      <UiAlert v-if="problem" severity="error" class="mt-3">
        {{ problem }}
      </UiAlert>
      <UiButton variant="danger" class="mt-4" :loading="busy" @click="remove">
        {{ t('account.deleteButton') }}
      </UiButton>
    </template>
    <RouterLink :to="{ name: 'login' }" class="mt-6 inline-block text-sm font-medium text-accent hover:underline">
      {{ done ? t('auth.logIn') : t('common.back') }}
    </RouterLink>
  </PublicCard>
</template>
