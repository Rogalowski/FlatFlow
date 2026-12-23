<script setup lang="ts">
/** The way into the public demo (stage 14): what the visitor gets and what happens to it. The copy
 *  is made by the button, not by opening the page (search engines open pages too). `?lang=` comes
 *  from the English home page. */
import { CalendarClock, MailX, Pencil } from '@lucide/vue'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import PublicCard from '@/components/PublicCard.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { applyLocale, isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()

if (isLocale(route.query.lang)) applyLocale(route.query.lang)

const facts = computed(() => [
  { icon: Pencil, text: t('demo.change') },
  { icon: CalendarClock, text: t('demo.expires') },
  { icon: MailX, text: t('demo.sendsNothing') },
])
const problem = ref('')
const busy = ref(false)

async function start() {
  busy.value = true
  problem.value = ''
  try {
    await session.startDemo()
    await router.push({ name: 'home' })
  } catch (error) {
    problem.value = errorMessage(error)
    busy.value = false
  }
}
</script>

<template>
  <PublicCard>
    <h1 class="text-3xl font-extrabold tracking-tight text-brand">
      {{ t('demo.try') }}
    </h1>
    <p class="mt-2 text-pretty text-muted">
      {{ t('demo.intro') }}
    </p>
    <ul class="mt-6 mb-7 flex flex-col gap-3 text-sm">
      <li v-for="fact in facts" :key="fact.text" class="flex gap-3">
        <component :is="fact.icon" class="mt-0.5 size-5 shrink-0 text-accent" aria-hidden="true" />
        <span class="text-pretty">{{ fact.text }}</span>
      </li>
    </ul>
    <UiAlert v-if="problem" severity="error" class="mb-4">
      {{ problem }}
    </UiAlert>
    <UiButton class="w-full" :loading="busy" @click="start">
      {{ t(busy ? 'demo.preparing' : 'demo.start') }}
    </UiButton>
    <p class="mt-6 text-center text-sm text-muted">
      {{ t('auth.haveAccount') }}
      <RouterLink :to="{ name: 'login' }" class="font-medium text-accent hover:underline">
        {{ t('auth.logIn') }}
      </RouterLink>
    </p>
  </PublicCard>
</template>
