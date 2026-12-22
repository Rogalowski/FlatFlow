<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import PublicCard from '@/components/PublicCard.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const { t, locale } = useI18n()
const session = useSessionStore()

const email = ref('')
const displayName = ref('')
const lastName = ref('')
const phone = ref('')
const sentTo = ref('')
const problem = ref('')
const busy = ref(false)

async function signUp() {
  busy.value = true
  problem.value = ''
  try {
    const body = {
      email: email.value.trim(),
      display_name: displayName.value.trim(),
      last_name: lastName.value.trim(),
      phone: phone.value.trim(),
      preferred_language: isLocale(locale.value) ? locale.value : 'pl',
    }
    await call(api.POST('/api/auth/signup/', { body }))
    sentTo.value = body.email
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PublicCard>
    <h1 class="mb-6 text-3xl font-bold tracking-tight text-forest">
      {{ t('auth.signUpTitle') }}
    </h1>
    <UiAlert v-if="!session.config?.allow_public_signup" severity="warn">
      {{ t('errors.signup_disabled') }}
    </UiAlert>
    <UiAlert v-else-if="sentTo" severity="success">
      {{ t('auth.signUpSent', { email: sentTo }) }}
    </UiAlert>
    <form v-else class="flex flex-col gap-4" @submit.prevent="signUp">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.displayName') }}
        <input v-model="displayName" class="field" autocomplete="given-name" required maxlength="80">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.lastName') }}
        <input v-model="lastName" class="field" autocomplete="family-name" required maxlength="100">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.phone') }}
        <input v-model="phone" type="tel" class="field" autocomplete="tel" required maxlength="30" :placeholder="t('auth.phoneHint')">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.email') }}
        <input v-model="email" type="email" class="field" autocomplete="email" required>
      </label>
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>
      <UiButton type="submit" :loading="busy">
        {{ t('auth.signUp') }}
      </UiButton>
    </form>
    <p class="mt-6 text-center text-sm text-muted">
      {{ t('auth.haveAccount') }}
      <RouterLink :to="{ name: 'login' }" class="font-medium text-sage hover:underline">
        {{ t('auth.logIn') }}
      </RouterLink>
    </p>
  </PublicCard>
</template>
