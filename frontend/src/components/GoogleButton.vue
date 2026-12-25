<script setup lang="ts">
/** „Continue with Google” under a login or sign-up form (stage 16), when the server has the keys. Its
 *  look is Google's: the fill, the line and the text colour of each theme, the spacing and the
 *  unchanged "G" (public/google-g.png, from their bundle of buttons). */
import { LoaderCircle } from '@lucide/vue'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiAlert from '@/components/ui/UiAlert.vue'
import { errorMessage } from '@/lib/feedback'
import { goTo } from '@/lib/leave'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const session = useSessionStore()
const logo = `${import.meta.env.BASE_URL}google-g.png`
const busy = ref(false)
const problem = ref('')

async function start() {
  busy.value = true
  problem.value = ''
  try {
    goTo((await call(api.POST('/api/auth/google/start/'))).url)
  } catch (error) {
    problem.value = errorMessage(error)
    busy.value = false
  }
}

/** Back from Google with the browser's button: the page returns as it was left. */
function ready() {
  busy.value = false
}
onMounted(() => window.addEventListener('pageshow', ready))
onBeforeUnmount(() => window.removeEventListener('pageshow', ready))
</script>

<template>
  <div v-if="session.config?.google_login">
    <p class="my-4 flex items-center gap-3 text-sm text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">
      {{ t('auth.or') }}
    </p>
    <button
      type="button"
      :disabled="busy"
      class="flex w-full items-center justify-center gap-2.5 rounded-lg border border-google-line bg-google px-3 py-2 text-sm font-medium text-google-ink transition-shadow hover:shadow-soft focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1 focus-visible:ring-offset-surface focus-visible:outline-none disabled:cursor-not-allowed"
      @click="start"
    >
      <LoaderCircle v-if="busy" class="size-[20px] animate-spin" aria-hidden="true" />
      <img v-else :src="logo" alt="" width="20" height="20">
      {{ t('auth.google') }}
    </button>
    <UiAlert v-if="problem" severity="error" class="mt-4">
      {{ problem }}
    </UiAlert>
  </div>
</template>
