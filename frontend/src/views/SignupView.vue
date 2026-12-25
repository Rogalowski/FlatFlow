<script setup lang="ts">
import { ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import GoogleButton from '@/components/GoogleButton.vue'
import PublicCard from '@/components/PublicCard.vue'
import SentMail from '@/components/SentMail.vue'
import TurnstileCheck from '@/components/TurnstileCheck.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { rememberLogin, type PendingLogin } from '@/lib/pending-login'
import { useSessionStore } from '@/stores/session'

const { t, locale } = useI18n()
const session = useSessionStore()

const email = ref('')
const displayName = ref('')
const sent = ref<PendingLogin | null>(null)
const asking = ref(true) // as in LoginView: the last mail counts until another has gone out
const problem = ref('')
const busy = ref(false)
const captcha = useTemplateRef('captcha') // only when the server has the keys of Cloudflare

async function signUp() {
  busy.value = true
  problem.value = ''
  try {
    const body = {
      email: email.value.trim(),
      display_name: displayName.value.trim(),
      preferred_language: isLocale(locale.value) ? locale.value : 'pl',
      challenge: crypto.randomUUID(),
      captcha: (await captcha.value?.take()) ?? '',
    }
    await call(api.POST('/api/auth/signup/', { body }))
    sent.value = rememberLogin(body.email, body.challenge)
    asking.value = false
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PublicCard>
    <h1 class="mb-6 text-3xl font-extrabold tracking-tight text-brand">
      {{ t('auth.signUpTitle') }}
    </h1>
    <UiAlert v-if="!session.config?.allow_public_signup" severity="warn">
      {{ t('errors.signup_disabled') }}
    </UiAlert>
    <SentMail
      v-else-if="sent && !asking"
      :challenge="sent.challenge"
      :message="t('auth.signUpSent', { email: sent.email })"
      @again="asking = true"
    />
    <form v-else class="flex flex-col gap-4" @focusin.once="captcha?.start()" @submit.prevent="signUp">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.displayName') }}
        <input v-model="displayName" class="field" autocomplete="given-name" required maxlength="80">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.email') }}
        <input v-model="email" type="email" class="field" autocomplete="email" required>
      </label>
      <TurnstileCheck
        v-if="session.config.turnstile_site_key"
        ref="captcha"
        :site-key="session.config.turnstile_site_key"
      />
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>
      <UiButton type="submit" :loading="busy">
        {{ t('auth.signUp') }}
      </UiButton>
      <UiButton v-if="sent" variant="ghost" @click="asking = false">
        {{ t('auth.haveCode') }}
      </UiButton>
    </form>
    <GoogleButton v-if="session.config?.allow_public_signup && (!sent || asking)" />
    <p class="mt-6 text-center text-sm text-muted">
      {{ t('auth.haveAccount') }}
      <RouterLink :to="{ name: 'login' }" class="font-medium text-accent hover:underline">
        {{ t('auth.logIn') }}
      </RouterLink>
    </p>
  </PublicCard>
</template>
