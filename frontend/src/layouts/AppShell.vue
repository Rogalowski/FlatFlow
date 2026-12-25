<script setup lang="ts">
import { ChartColumn, Coffee, Download, Ellipsis, LogOut, Mail, Moon, Plus, Sun, User } from '@lucide/vue'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute, useRouter } from 'vue-router'

import AccountDialog from '@/components/AccountDialog.vue'
import ApartmentSwitcher from '@/components/ApartmentSwitcher.vue'
import AppCredits from '@/components/AppCredits.vue'
import BrandMark from '@/components/BrandMark.vue'
import ContactPanel from '@/components/ContactPanel.vue'
import DemoBanner from '@/components/DemoBanner.vue'
import InstallPanel from '@/components/InstallPanel.vue'
import LanguageSwitch from '@/components/LanguageSwitch.vue'
import NewApartmentDialog from '@/components/NewApartmentDialog.vue'
import NotificationBell from '@/components/NotificationBell.vue'
import SectionIcon from '@/components/SectionIcon.vue'
import SectionTab from '@/components/SectionTab.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiMenu, { type MenuItem } from '@/components/ui/UiMenu.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { isInstalledApp } from '@/lib/install'
import { isDark, setDark } from '@/lib/theme'
import { sectionsOf, type Section } from '@/navigation'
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
const confirm = useConfirm()
const creating = ref(false)
const accountOpen = ref(false)
const contactOpen = ref(false)
const installOpen = ref(false)

watch(
  () => session.apartmentId,
  (id) => {
    if (id !== null) apartment.load(id).catch(feedback.fail)
  },
  { immediate: true },
)

const apartments = computed(() => session.me?.apartments ?? [])
const sections = computed(() => sectionsOf(session.membership))
/** Only the owner of a rental needs the last name and phone of the tenants (D6 of stage 13). */
const incomplete = computed(
  () => !!session.me && !session.isDemo && (!session.me.last_name || !session.me.phone) && apartments.value.some((a) => a.kind === 'RENTAL' && !a.is_owner),
)
/** Voluntary donations (stage 13): a plain link, only when the server has one. */
const donateUrl = computed(() => session.config?.donate_url ?? '')
const logoutLabel = computed(() => t(session.isDemo ? 'demo.end' : 'nav.logout'))
const themeLabel = computed(() => t(isDark.value ? 'nav.light' : 'nav.dark'))
/** What belongs to the app, not to the apartment: the "More" menu has it under the other sections. */
const moreItems = computed<MenuItem[]>(() => [
  // On a phone the top bar has no room for the plus button
  ...(session.canCreateApartment ? [{ label: t('shell.newApartment'), icon: Plus, command: () => (creating.value = true) }] : []),
  ...(session.me?.is_superuser ? [{ label: t('nav.usage'), icon: ChartColumn, command: () => void router.push({ name: 'usage' }) }] : []),
  ...(session.me ? [{ label: t('account.title'), icon: User, command: () => (accountOpen.value = true) }] : []),
  { label: t('contact.title'), icon: Mail, command: () => (contactOpen.value = true) },
  ...(isInstalledApp.value ? [] : [{ label: t('install.title'), icon: Download, command: () => (installOpen.value = true) }]),
  { label: themeLabel.value, icon: isDark.value ? Sun : Moon, command: () => setDark(!isDark.value) },
  ...(donateUrl.value ? [{ label: t('nav.donate'), icon: Coffee, command: () => void window.open(donateUrl.value, '_blank', 'noopener,noreferrer') }] : []),
  { label: logoutLabel.value, icon: LogOut, command: logout },
])

function isActive(section: Section): boolean {
  const name = String(route.name)
  return name === section.name || (section.includes?.includes(name) ?? false)
}

async function leave() {
  const reason = session.isDemo ? 'demo' : 'logout'
  try {
    await session.logout()
    leaveToLogin(reason)
  } catch (error) {
    feedback.fail(error)
  }
}

/** The end of the demo deletes the copy: ask first. */
function logout() {
  if (session.isDemo) confirm.require({ message: t('demo.endConfirm'), accept: leave })
  else void leave()
}

// The bell's counter comes with /me: refresh it now and then, and when the tab is shown again.
// A /me without a session (expired, logged out in another tab) ends this one too
let timer: number | undefined
function refresh() {
  if (document.visibilityState !== 'visible') return
  const reason = session.isDemo ? 'demo' : 'expired'
  session
    .refreshMe()
    .then(() => {
      if (!session.me) leaveToLogin(reason)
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
  <div class="min-h-dvh bg-canvas lg:pl-60">
    <!-- Side bar (desktop) -->
    <aside class="fixed inset-y-0 left-0 hidden w-60 flex-col border-r border-line bg-surface px-4 py-5 lg:flex">
      <RouterLink :to="{ name: 'home' }" class="mb-8 rounded-lg px-2 focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none">
        <BrandMark />
      </RouterLink>
      <nav v-if="session.apartmentId" class="flex min-h-0 flex-col gap-1 overflow-y-auto p-0.5">
        <RouterLink
          v-for="section in sections.all"
          :key="section.name"
          :to="{ name: section.name, params: { apartmentId: session.apartmentId } }"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium transition-colors focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
          :class="isActive(section) ? 'bg-brand text-on-fill' : 'text-ink/75 hover:bg-tint hover:text-brand'"
        >
          <SectionIcon :icon="section.icon" :tone="section.tone" />
          {{ t(`nav.${section.name}`) }}
        </RouterLink>
      </nav>
      <nav v-if="session.me?.is_superuser" class="mt-6 flex flex-col gap-1 p-0.5" :aria-label="t('nav.admin')">
        <p class="px-3 pb-1 text-sm text-muted">
          {{ t('nav.admin') }}
        </p>
        <RouterLink
          :to="{ name: 'usage' }"
          class="flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium transition-colors focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
          :class="route.name === 'usage' ? 'bg-brand text-on-fill' : 'text-ink/75 hover:bg-tint hover:text-brand'"
        >
          <SectionIcon :icon="ChartColumn" tone="other" />
          {{ t('nav.usage') }}
        </RouterLink>
      </nav>
      <button
        type="button"
        class="mx-0.5 mt-auto flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium text-ink/75 transition-colors hover:bg-tint hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
        @click="contactOpen = true"
      >
        <Mail class="size-5" />
        {{ t('contact.title') }}
      </button>
      <button
        v-if="!isInstalledApp"
        type="button"
        class="mx-0.5 flex items-center gap-3 rounded-lg px-3 py-2.5 text-left font-medium text-ink/75 transition-colors hover:bg-tint hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
        @click="installOpen = true"
      >
        <Download class="size-5" />
        {{ t('install.title') }}
      </button>
      <button
        type="button"
        class="mx-0.5 flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium text-ink/75 transition-colors hover:bg-tint hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
        @click="setDark(!isDark)"
      >
        <component :is="isDark ? Sun : Moon" class="size-5" />
        {{ themeLabel }}
      </button>
      <a
        v-if="donateUrl"
        :href="donateUrl"
        target="_blank"
        rel="noopener noreferrer"
        class="mx-0.5 flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium text-ink/75 transition-colors hover:bg-tint hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
      >
        <Coffee class="size-5" />
        {{ t('nav.donate') }}
      </a>
      <button
        type="button"
        class="mx-0.5 flex items-center gap-3 rounded-lg px-3 py-2.5 font-medium text-ink/75 transition-colors hover:bg-tint hover:text-brand focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
        @click="logout"
      >
        <LogOut class="size-5" />
        {{ logoutLabel }}
      </button>
    </aside>

    <!-- Top bar -->
    <header class="sticky top-0 z-20 bg-canvas/90 backdrop-blur">
      <div class="mx-auto flex max-w-6xl items-center gap-2 px-3 py-2.5 sm:px-5">
        <RouterLink :to="{ name: 'home' }" class="lg:hidden">
          <BrandMark compact />
        </RouterLink>
        <div class="ml-auto flex min-w-0 items-center gap-1 lg:ml-0 lg:flex-1">
          <ApartmentSwitcher v-if="apartments.length" class="min-w-0" />
          <button
            v-if="session.canCreateApartment"
            type="button"
            class="hidden shrink-0 rounded-lg p-2 text-accent hover:bg-tint sm:block"
            :aria-label="t('shell.newApartment')"
            :title="t('shell.newApartment')"
            @click="creating = true"
          >
            <Plus class="size-4" />
          </button>
        </div>
        <div class="flex shrink-0 items-center gap-1 sm:gap-2">
          <button
            v-if="session.me"
            type="button"
            class="inline-flex h-9 max-w-24 items-center gap-1.5 rounded-lg border border-line bg-surface px-2 text-xs font-medium text-ink transition-colors hover:bg-canvas sm:max-w-48 sm:px-2.5"
            :aria-label="`${t('account.title')}: ${session.me.display_name}`"
            :title="t('account.title')"
            @click="accountOpen = true"
          >
            <span
              class="size-2.5 shrink-0 rounded-full ring-1 ring-ink/25"
              aria-hidden="true"
              :style="{ backgroundColor: session.me.color_hex }"
            />
            <span class="text-left leading-tight max-md:line-clamp-2 max-md:wrap-break-word max-md:hyphens-auto md:truncate">{{ session.me.display_name }}</span>
          </button>
          <LanguageSwitch compact />
          <NotificationBell />
        </div>
      </div>
    </header>

    <main class="mx-auto max-w-6xl px-3 pt-2 pb-24 sm:px-5 lg:pb-10">
      <DemoBanner v-if="session.me?.demo_until" :until="session.me.demo_until" @end="logout" />
      <!-- K9 of stage 7: an older account without last name or phone, not blocked -->
      <div v-if="incomplete" class="mb-4 flex flex-wrap items-center gap-2 rounded-lg bg-warn-tint px-4 py-2.5 text-sm">
        <span class="mr-auto">{{ t('shell.completeProfile') }}</span>
        <UiButton size="sm" variant="outline" @click="accountOpen = true">
          {{ t('shell.completeProfileButton') }}
        </UiButton>
      </div>
      <RouterView />
      <AppCredits class="mt-10" />
    </main>

    <!-- Bottom bar (phone) -->
    <nav
      v-if="session.apartmentId"
      class="fixed inset-x-0 bottom-0 z-20 flex border-t border-line bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <SectionTab v-for="section in sections.bar" :key="section.name" :section="section" :active="isActive(section)" />
      <UiMenu :items="moreItems" up sheet class="flex flex-1">
        <template #trigger="{ toggle, open }">
          <button
            type="button"
            class="flex w-full flex-col items-center gap-0.5 pt-1.5 pb-2 text-xs font-medium text-muted"
            aria-haspopup="menu"
            :aria-expanded="open"
            @click="toggle"
          >
            <span class="grid size-8 place-items-center"><Ellipsis class="size-5" /></span>
            {{ t('nav.more') }}
          </button>
        </template>
        <template v-if="sections.more.length" #before="{ close }">
          <div class="flex">
            <SectionTab
              v-for="section in sections.more"
              :key="section.name"
              :section="section"
              :active="isActive(section)"
              @click="close()"
            />
          </div>
        </template>
      </UiMenu>
    </nav>

    <NewApartmentDialog v-model:visible="creating" />
    <AccountDialog v-model:visible="accountOpen" />
    <UiDialog v-model:visible="contactOpen" :header="t('contact.title')">
      <ContactPanel @sent="contactOpen = false" />
    </UiDialog>
    <UiDialog v-model:visible="installOpen" :header="t('install.title')">
      <InstallPanel />
    </UiDialog>
  </div>
</template>
