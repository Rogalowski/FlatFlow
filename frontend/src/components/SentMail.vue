<script setup lang="ts">
/**
 * After a login mail went out: the code from it, for an installed app, where the link opens in the
 * browser instead (stage 15). Where the app and the browser share their cookies, the link logs in
 * both: this window finds out when the person comes back to it.
 */
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call } from '@/api/client'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { errorMessage } from '@/lib/feedback'
import { forgetLogin } from '@/lib/pending-login'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ challenge: string; message: string }>()
defineEmits<{ again: [] }>()

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()

const code = ref('')
const problem = ref('')
const busy = ref(false)

async function enter() {
  forgetLogin()
  await router.replace({ name: 'home' })
}

async function logIn() {
  busy.value = true
  problem.value = ''
  try {
    const body = { challenge: props.challenge, code: code.value.replace(/\D/g, '') }
    session.open(await call(api.POST('/api/auth/verify-code/', { body })))
    await enter()
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    busy.value = false
  }
}

/** Not `refreshMe()`: its late "nobody is logged in" could end the session the code has just opened. */
function comeBack() {
  if (document.visibilityState !== 'visible' || busy.value) return
  call(api.GET('/api/auth/me/'))
    .then((me) => {
      session.open(me)
      return enter()
    })
    .catch(() => {})
}
onMounted(() => {
  window.addEventListener('focus', comeBack)
  document.addEventListener('visibilitychange', comeBack)
})
onBeforeUnmount(() => {
  window.removeEventListener('focus', comeBack)
  document.removeEventListener('visibilitychange', comeBack)
})
</script>

<template>
  <UiAlert severity="success">
    {{ message }}
  </UiAlert>
  <form class="mt-6 flex flex-col gap-4" @submit.prevent="logIn">
    <div class="flex flex-col gap-1.5">
      <label for="login-code" class="text-sm font-medium">{{ t('auth.code') }}</label>
      <p id="login-code-hint" class="text-sm text-pretty text-muted">
        {{ t('auth.codeHint') }}
      </p>
      <input
        id="login-code"
        v-model="code"
        class="field text-xl tracking-widest tabular-nums sm:text-xl"
        inputmode="numeric"
        autocomplete="one-time-code"
        pattern="\s*(\d\s*){8}"
        :title="t('auth.codeFormat')"
        aria-describedby="login-code-hint"
        required
      >
    </div>
    <UiAlert v-if="problem" severity="error">
      {{ problem }}
    </UiAlert>
    <UiButton type="submit" :loading="busy">
      {{ t('auth.logIn') }}
    </UiButton>
  </form>
  <slot />
  <UiButton variant="ghost" size="sm" class="mt-4" @click="$emit('again')">
    {{ t('auth.otherEmail') }}
  </UiButton>
</template>
