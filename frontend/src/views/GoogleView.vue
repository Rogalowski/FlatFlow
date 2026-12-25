<script setup lang="ts">
/** The way back from Google (stage 16): logs in, or asks for the name of a new account. */
import { LoaderCircle } from '@lucide/vue'
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import { api, call, type Schemas } from '@/api/client'
import PublicCard from '@/components/PublicCard.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { forgetLogin } from '@/lib/pending-login'
import { useSessionStore, type Me } from '@/stores/session'

const { t, locale } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()

const fresh = ref<Schemas['GoogleNewOut'] | null>(null)
const displayName = ref('')
const problem = ref('')
const busy = ref(false)

async function enter(me: Me) {
  session.open(me)
  forgetLogin()
  await router.replace({ name: 'home' })
}

onMounted(async () => {
  const { code, state, error } = route.query
  if (error === 'access_denied') {
    await router.replace({ name: 'login' }) // changed their mind at Google
    return
  }
  if (typeof code !== 'string' || typeof state !== 'string') {
    problem.value = t('errors.google_failed')
    return
  }
  try {
    const answer = await call(api.POST('/api/auth/google/', { body: { code, state } }))
    if (answer.me) await enter(answer.me)
    else fresh.value = answer.new ?? null
  } catch (failure) {
    problem.value = errorMessage(failure)
  }
})

async function signUp() {
  if (!fresh.value) return
  busy.value = true
  problem.value = ''
  try {
    const body = {
      ticket: fresh.value.ticket,
      display_name: displayName.value.trim(),
      preferred_language: isLocale(locale.value) ? locale.value : 'pl',
    }
    await enter(await call(api.POST('/api/auth/google/signup/', { body })))
  } catch (failure) {
    problem.value = errorMessage(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <PublicCard>
    <h1 :class="fresh ? 'mb-2 text-3xl font-extrabold tracking-tight text-brand' : 'sr-only'">
      {{ fresh ? t('auth.signUpTitle') : t('auth.logIn') }}
    </h1>
    <div v-if="!fresh && !problem" class="flex items-center gap-3 text-muted">
      <LoaderCircle class="size-6 animate-spin text-accent" aria-hidden="true" />
      {{ t('auth.verifying') }}
    </div>
    <form v-if="fresh" class="flex flex-col gap-4" @submit.prevent="signUp">
      <p class="mb-2 text-pretty wrap-break-word text-muted">
        {{ t('auth.googleNew', { email: fresh.email }) }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.displayName') }}
        <input v-model="displayName" name="display-name" class="field" autocomplete="given-name" enterkeyhint="done" required maxlength="80" autofocus>
      </label>
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>
      <UiButton type="submit" :loading="busy">
        {{ t('auth.signUp') }}
      </UiButton>
      <p class="text-sm text-pretty text-muted">
        {{ t('auth.googleOther') }}
      </p>
    </form>
    <UiAlert v-else-if="problem" severity="error">
      {{ problem }}
    </UiAlert>
    <RouterLink v-if="fresh || problem" :to="{ name: 'login' }" class="mt-4 inline-block font-medium text-accent hover:underline">
      {{ t('auth.logIn') }}
    </RouterLink>
    <p v-if="problem && !fresh && session.config?.allow_public_signup" class="mt-4 text-sm text-muted">
      {{ t('auth.noAccount') }}
      <RouterLink :to="{ name: 'signup' }" class="font-medium text-accent hover:underline">
        {{ t('auth.signUp') }}
      </RouterLink>
    </p>
  </PublicCard>
</template>
