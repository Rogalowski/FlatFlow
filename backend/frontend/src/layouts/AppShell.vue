<script setup lang="ts">
import { art } from '@/lib/art'
import { ChartColumn, Ellipsis, LogOut, Plus, User } from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import AccountDialog from '@/components/AccountDialog.vue'
import ApartmentSwitcher from '@/components/ApartmentSwitcher.vue'
import BrandMark from '@/components/BrandMark.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'
import NewApartmentDialog from '@/components/NewApartmentDialog.vue'
import NotificationBell from '@/components/NotificationBell.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import { useFeedback } from '@/lib/feedback'
import { SECTIONS, type Section } from '@/navigation'
import { leaveToLogin } from '@/session-end'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

const POLL_MS = 60_000

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const session = useSessionStore()
const apartment = useApartmentStore()
const feedback = useFeedback()
const creating = ref(false)
const accountOpen = ref(false)

watch(
  () => session.apartmentId,
  (id) => {
    if (id !== null) apartment.load(id).catch(feedback.fail)
  },
  { immediate: true },
)

const apartments = computed(() => session.me?.apartments ?? [])
const sections = computed(() => SECTIONS.filter((s) => !s.owner || session.isOwner))
const barSections = computed(() => sections.value.filter((s) => !s.more))
const moreItems = computed<MenuItem[]>(() => [
  ...sections.value.filter((s) => s.more).map((s) => ({ label: t(`nav.${s.name}`), command: () => go(s) })),
  ...(session.me?.is_superuser ? [{ label: t('nav.usage'), command: () => void router.push({ name: 'usage' }) }] : []),
  ...(session.me ? [{ label: t('account.title'), command: () => (accountOpen.value = true) }] : []),
  { label: t('nav.logout'), command: logout },
])

function go(section: Section) {
  void router.push({ name: section.name, params: { apartmentId: session.apartmentId } })
}

function isActive(section: Section): boolean {
  const name = String(route.name)
  return name === section.name || (section.includes?.includes(name) ?? false)
}

async function logout() {
  try {
    await session.logout()
    leaveToLogin('logout')
  } catch (error) {
    feedback.fail(error)
  }
}

// The bell's counter comes with /me: refresh it now and then, and when the tab is shown again.
// A /me without a session (expired, logged out in another tab) ends this one too
let timer: number | undefined
function refresh() {
  if (document.visibilityState !== 'visible') return
  session
    .refreshMe()
    .then(() => {
      if (!session.me) leaveToLogin('expired')
    })
    .catch(() => {})
}
onMounted(() => {
  timer = window.setInterval(refresh, POLL_MS)
  document.addEventListener('visibilitychange', refresh)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  document.removeEventListener('visibilitychange', refresh)
})
</script>

<template>
  <div class="min-h-dvh bg-canvas lg:pl-64">
    <!-- Side bar (desktop): Forest with a band of firs at the bottom (L2 of stage 11) -->
    <aside class="fixed inset-y-0 left-0 hidden w-64 flex-col overflow-hidden bg-forest px-4 py-5 text-white lg:flex">
      <RouterLink :to="{ name: 'home' }" class="mb-8 px-2">
        <BrandMark inverse />
      </RouterLink>
      <nav v-if="session.apartmentId" class="relative z-10 flex min-h-0 flex-col gap-1 overflow-y-auto">
        <RouterLink
          v-for="section in sections"
          :key="section.name"
          :to="{ name: section.name, params: { apartmentId: session.apartmentId } }"
          class="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors"
          :class="isActive(section) ? 'bg-leaf text-forest shadow-soft' : 'text-white/75 hover:bg-white/10 hover:text-white'"
        >
          <component :is="section.icon" class="size-5" />
          {{ t(`nav.${section.name}`) }}
        </RouterLink>
      </nav>
      <nav v-if="session.me?.is_superuser" class="relative z-10 mt-6 flex flex-col gap-1" :aria-label="t('nav.admin')">
        <p class="px-3 pb-1 text-[11px] font-semibold tracking-[0.14em] text-white/70 uppercase">
          {{ t('nav.admin') }}
        </p>
        <RouterLink
          :to="{ name: 'usage' }"
          class="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors"
          :class="route.name === 'usage' ? 'bg-leaf text-forest shadow-soft' : 'text-white/75 hover:bg-white/10 hover:text-white'"
        >
          <ChartColumn class="size-5" />
          {{ t('nav.usage') }}
        </RouterLink>
      </nav>
      <button
        type="button"
        class="relative z-10 mt-auto mb-24 flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium text-white/75 hover:bg-white/10 hover:text-white"
        @click="logout"
      >
        <LogOut class="size-5" />
        {{ t('nav.logout') }}
      </button>
      <img :src="art('forest')" alt="" aria-hidden="true" loading="lazy" class="pointer-events-none absolute inset-x-0 bottom-0 h-32 w-full object-cover object-bottom opacity-50">
    </aside>

    <!-- Top bar -->
    <header class="sticky top-0 z-20 flex items-center gap-2 border-b border-line bg-surface/90 px-3 py-2 backdrop-blur sm:px-5">
      <RouterLink :to="{ name: 'home' }" class="lg:hidden">
        <BrandMark compact />
      </RouterLink>
      <div class="ml-auto flex min-w-0 items-center gap-1 lg:ml-0 lg:flex-1">
        <ApartmentSwitcher v-if="apartments.length" />
        <button
          v-if="session.canCreateApartment"
          type="button"
          class="rounded-lg p-2 text-sage hover:bg-leaf"
          :aria-label="t('shell.newApartment')"
          :title="t('shell.newApartment')"
          @click="creating = true"
        >
          <Plus class="size-4" />
        </button>
      </div>
      <div class="flex items-center gap-1 sm:gap-2">
        <button
          v-if="session.me"
          type="button"
          class="inline-flex max-w-36 items-center gap-1.5 rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink transition-colors hover:bg-canvas sm:max-w-48"
          :aria-label="t('account.title')"
          :title="t('account.title')"
          @click="accountOpen = true"
        >
          <span
            class="size-2.5 shrink-0 rounded-full ring-1 ring-black/10"
            aria-hidden="true"
            :style="{ backgroundColor: session.me.color_hex }"
          />
          <span class="hidden truncate sm:inline">{{ session.me.display_name }}</span>
          <User class="size-3.5 shrink-0 text-muted sm:hidden" aria-hidden="true" />
        </button>
        <LanguageSwitch />
        <NotificationBell />
      </div>
    </header>

    <main class="mx-auto max-w-6xl px-3 pt-4 pb-24 sm:px-5 lg:pb-10">
      <!-- K9 of stage 7: an older account without last name or phone, not blocked -->
      <div v-if="session.me && (!session.me.last_name || !session.me.phone)" class="mb-4 flex flex-wrap items-center gap-2 rounded-lg bg-warn-tint px-4 py-2.5 text-sm">
        <span class="mr-auto">{{ t('shell.completeProfile') }}</span>
        <UiButton size="sm" variant="outline" @click="accountOpen = true">
          {{ t('shell.completeProfileButton') }}
        </UiButton>
      </div>
      <RouterView />
    </main>

    <!-- Bottom bar (phone) -->
    <nav
      v-if="session.apartmentId"
      class="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <RouterLink
        v-for="section in barSections"
        :key="section.name"
        :to="{ name: section.name, params: { apartmentId: session.apartmentId } }"
        class="flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] font-medium"
        :class="isActive(section) ? 'text-forest' : 'text-muted'"
      >
        <component :is="section.icon" class="size-5" />
        {{ t(`nav.${section.name}`) }}
      </RouterLink>
      <UiMenu :items="moreItems" up class="flex flex-1">
        <template #trigger="{ toggle, open }">
          <button
            type="button"
            class="flex w-full flex-col items-center gap-0.5 py-2 text-[11px] font-medium text-muted"
            aria-haspopup="menu"
            :aria-expanded="open"
            @click="toggle"
          >
            <Ellipsis class="size-5" />
            {{ t('nav.more') }}
          </button>
        </template>
      </UiMenu>
    </nav>

    <NewApartmentDialog v-model:visible="creating" />
    <AccountDialog v-model:visible="accountOpen" />
  </div>
</template>
