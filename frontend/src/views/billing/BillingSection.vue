<script setup lang="ts">
/** Media: the tabs [Bills] | [Usage charts] | [Tariffs and meters (owner)] above their view. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const route = useRoute()
const session = useSessionStore()

const tabs = computed(() => [
  { name: 'billing', label: t('billing.tabs.bills'), active: route.name === 'billing' || route.name === 'period' },
  { name: 'charts', label: t('billing.tabs.charts'), active: route.name === 'charts' },
  { name: 'tariffs', label: t('billing.tabs.tariffs'), active: route.name === 'tariffs' },
])
</script>

<template>
  <div class="flex flex-col gap-4">
    <nav class="flex gap-1 overflow-x-auto border-b border-line" :aria-label="t('nav.billing')">
      <RouterLink
        v-for="tab in tabs"
        :key="tab.name"
        :to="{ name: tab.name, params: { apartmentId: session.apartmentId } }"
        class="-mb-px border-b-2 px-3 py-2 text-sm font-medium whitespace-nowrap"
        :class="tab.active ? 'border-forest text-forest' : 'border-transparent text-muted hover:text-ink'"
      >
        {{ tab.label }}
      </RouterLink>
    </nav>
    <RouterView />
  </div>
</template>
