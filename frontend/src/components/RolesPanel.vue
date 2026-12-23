<script setup lang="ts">
/** Who I am in each of my apartments (owner, runs the home, helps, lives there, used to live), and
 *  for who helps: the parts they edit. */
import { computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useLoad } from '@/lib/useLoad'
import { cardRoleKey, MODULES, roleKey, usesAny } from '@/navigation'
import { useSessionStore, type Membership } from '@/stores/session'

const { t } = useI18n()
const session = useSessionStore()
// Whether the owner lives here, or a tenant moved out, is only known to the overview
const cards = useLoad(() => call(api.GET('/api/apartments/overview/')))
onMounted(cards.reload)

const rows = computed(() =>
  (session.me?.apartments ?? []).map((mine) => {
    const card = cards.data.value?.find((c) => c.id === mine.id)
    const role = card ? cardRoleKey(card, mine) : roleKey(mine)
    return { id: mine.id, name: mine.name, role, parts: role === 'shell.coLead' ? partsOf(mine) : '' }
  }),
)

function partsOf(mine: Membership): string {
  return MODULES.filter((m) => usesAny(mine, [m.value]) && mine.manages.includes(m.value))
    .map((m) => t(`modules.${m.value}`))
    .join(', ')
}
</script>

<template>
  <section v-if="rows.length" class="flex flex-col gap-1.5">
    <h3 class="text-sm font-medium">
      {{ t('account.roles') }}
    </h3>
    <ul class="divide-y divide-line rounded-lg border border-line px-3 text-sm">
      <li v-for="row in rows" :key="row.id" class="flex flex-wrap items-baseline justify-between gap-x-4 py-2">
        <span class="min-w-0 break-words">{{ row.name }}</span>
        <UiSkeleton v-if="cards.loading.value" width="6rem" height="1rem" />
        <span v-else class="font-medium text-brand">{{ t(row.role) }}</span>
        <span v-if="row.parts" class="w-full text-xs text-muted">{{ t('account.manages', { parts: row.parts }) }}</span>
      </li>
    </ul>
  </section>
</template>
