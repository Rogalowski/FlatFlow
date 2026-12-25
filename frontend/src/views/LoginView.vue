<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { api, call } from '@/api/client'
import GoogleButton from '@/components/GoogleButton.vue'
import PublicCard from '@/components/PublicCard.vue'
import SentMail from '@/components/SentMail.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { errorMessage } from '@/lib/feedback'
import { pendingLogin, rememberLogin } from '@/lib/pending-login'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const session = useSessionStore()

const sent = ref(pendingLogin())
/** The form for a new mail. The last one still counts until another has gone out: its code may be on the
 *  way, and there is a limit of mails. */
const asking = ref(!sent.value)
const email = ref(sent.value?.email ?? '')
/** Development only (`MAGIC_LINK_IN_RESPONSE`): the backend answers with the link it mailed, or
 *  `null` when it made none (no active account with that address). `undefined`: production. */
const devLink = ref<string | null | undefined>(undefined)
const problem = ref('')
const busy = ref(false)
/** Why the user is here again (see `session-end.ts`). */
const notice = computed(() => {
  if (route.query.reason === 'expired') return t('auth.sessionExpired')
  if (route.query.reason === 'demo') return t('demo.ended')
  if (route.query.reason === 'revoked') return t('errors.access_revoked')
  return ''
})

async function send() {
  busy.value = true
  problem.value = ''
  try {
    const body = { email: email.value.trim(), challenge: crypto.randomUUID() }
    const answer = await call(api.POST('/api/auth/request-link/', { body }))
    devLink.value = answer?.link
    sent.value = rememberLogin(body.email, body.challenge)
    asking.value = false
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    busy.value = false
  }
}

function again() {
  asking.value = true
  problem.value = ''
}
</script>

<template>
  <PublicCard>
    <h1 class="text-3xl font-extrabold tracking-tight text-brand">
      {{ t('auth.logIn') }}
    </h1>
    <p class="mt-2 mb-7 text-muted">
      {{ t('auth.tagline') }}
    </p>
    <UiAlert v-if="notice" severity="warn" class="mb-4">
      {{ notice }}
    </UiAlert>
    <SentMail v-if="sent && !asking" :challenge="sent.challenge" :message="t('auth.linkSent', { email: sent.email })" @again="again">
      <UiAlert v-if="devLink === null" severity="warn" class="mt-4">
        {{ t('auth.devNoLink') }}
      </UiAlert>
      <p v-else-if="devLink" class="mt-4 text-sm text-muted">
        {{ t('auth.devLink') }}
        <a :href="devLink" class="block break-all font-medium text-accent hover:underline">{{ devLink }}</a>
      </p>
      <p class="mt-5 text-sm text-pretty text-muted">
        {{ t('auth.invited') }}
      </p>
    </SentMail>
    <form v-else class="flex flex-col gap-4" @submit.prevent="send">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.email') }}
        <input v-model="email" type="email" class="field" autocomplete="email" required autofocus>
      </label>
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>
      <UiButton type="submit" :loading="busy">
        {{ t('auth.sendLink') }}
      </UiButton>
      <UiButton v-if="sent" variant="ghost" @click="asking = false">
        {{ t('auth.haveCode') }}
      </UiButton>
    </form>
    <GoogleButton v-if="!sent || asking" />
    <p v-if="session.config?.allow_public_signup" class="mt-6 text-center text-sm text-muted">
      {{ t('auth.noAccount') }}
      <RouterLink :to="{ name: 'signup' }" class="font-medium text-accent hover:underline">
        {{ t('auth.signUp') }}
      </RouterLink>
    </p>
    <div v-if="session.config?.allow_demo" class="mt-8 border-t border-line pt-6 text-center text-sm text-muted">
      <p>{{ t('demo.lookFirst') }}</p>
      <RouterLink
        :to="{ name: 'demo' }"
        class="mt-3 flex justify-center rounded-lg border border-line bg-surface px-4 py-2 font-medium text-ink transition-colors hover:border-accent hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
      >
        {{ t('demo.try') }}
      </RouterLink>
    </div>
  </PublicCard>
</template>
