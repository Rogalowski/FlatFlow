<script setup lang="ts">
/**
 * The apartment switcher of the top bar (R12 of stage 8): a button with the current apartment,
 * a panel of cards (theme, role, address, residents, what is to pay or collect, the next own
 * cleaning). The cards are links: Tab and Enter work natively, Esc closes (`UiDropdown`). The
 * numbers load when the panel opens; without them the names from `/me` are shown.
 */
import { Building2, ChevronDown, Users } from '@lucide/vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import CoverArt from '@/components/CoverArt.vue'
import StatusTag from '@/components/StatusTag.vue'
import UiDropdown from '@/components/ui/UiDropdown.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { isLocale, type Locale } from '@/i18n'
import { compare } from '@/lib/decimal'
import { day, money } from '@/lib/format'
import { useLoad } from '@/lib/useLoad'
import { cardRoleKey, roleKey } from '@/navigation'
import { useSessionStore } from '@/stores/session'

type Card = Schemas['ApartmentCardOut']

const { t, locale } = useI18n()
const session = useSessionStore()
const lang = computed<Locale>(() => (isLocale(locale.value) ? locale.value : 'pl'))
const cards = useLoad(() => call(api.GET('/api/apartments/overview/')))

const current = computed(() => session.me?.apartments.find((a) => a.id === session.apartmentId) ?? null)
/** The names alone (from `/me`) until the numbers come, or when they fail. */
const plain = computed<Card[]>(() =>
  (session.me?.apartments ?? []).map((a) => ({
    id: a.id,
    name: a.name,
    address: '',
    is_owner: a.is_owner,
    kind: a.kind,
    role: a.is_owner ? 'OWNER' : 'TENANT',
    theme_preset: 'MODERN_TOWER',
    residents_count: null,
    amount: null,
    overdue: false,
    next_cleaning: null,
  })),
)
const detailed = computed(() => !!cards.data.value)
const list = computed(() => cards.data.value ?? plain.value)

function role(card: Card): string {
  return cardRoleKey(card, session.me?.apartments.find((a) => a.id === card.id))
}

/** Nothing to pay or collect in a family, and without bills. */
function amountText(card: Card): string {
  if (card.amount === null) return ''
  if (compare(card.amount, '0') <= 0) return t('shell.settled')
  const amount = money(card.amount, lang.value)
  return card.is_owner ? t('shell.toCollect', { amount }) : t('shell.toPay', { amount })
}
</script>

<template>
  <UiDropdown align="left" sheet @open="cards.reload">
    <template #trigger="{ toggle, open }">
      <button
        type="button"
        class="field flex h-9 max-w-52 min-w-0 items-center gap-1 px-2 py-0 text-left sm:max-w-72 md:gap-2 md:px-3"
        :aria-expanded="open"
        @click="toggle"
      >
        <Building2 class="hidden size-4 shrink-0 text-accent md:block" aria-hidden="true" />
        <span class="sr-only">{{ t('shell.apartments') }}:</span>
        <!-- On a phone a long name takes two small lines instead of losing its end -->
        <span class="text-xs/tight font-medium max-md:line-clamp-2 max-md:wrap-break-word max-md:hyphens-auto md:truncate md:text-sm md:font-normal">{{ current?.name ?? t('shell.apartments') }}</span>
        <span v-if="current" class="hidden shrink-0 text-xs text-muted lg:inline">{{ t(roleKey(current)) }}</span>
        <ChevronDown class="ml-auto size-4 shrink-0 text-muted max-[24rem]:hidden" aria-hidden="true" />
      </button>
    </template>
    <template #default="{ close }">
      <div class="max-h-[70dvh] overflow-y-auto sm:w-[22rem]">
        <p class="px-2 pt-1 pb-2 text-sm text-muted">
          {{ t('shell.apartments') }}
        </p>
        <div v-if="cards.loading.value && !detailed" class="flex flex-col gap-2 p-2">
          <UiSkeleton v-for="a in plain" :key="a.id" height="3rem" />
        </div>
        <ul v-else class="flex flex-col gap-1">
          <li v-for="card in list" :key="card.id">
            <RouterLink
              :to="{ name: 'dashboard', params: { apartmentId: card.id } }"
              :aria-current="card.id === session.apartmentId ? 'page' : undefined"
              class="flex gap-3 rounded-lg p-2 hover:bg-canvas focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
              :class="card.id === session.apartmentId ? 'bg-tint' : ''"
              @click="close(false)"
            >
              <span class="h-12 w-16 shrink-0 overflow-hidden rounded-md border border-line">
                <CoverArt :theme="card.theme_preset" />
              </span>
              <span class="flex min-w-0 flex-1 flex-col gap-0.5 text-sm">
                <span class="truncate font-semibold text-ink">{{ card.name }}</span>
                <span class="truncate text-xs text-muted">
                  {{ t(role(card)) }}<template v-if="card.address"> · {{ card.address }}</template>
                </span>
                <template v-if="detailed">
                  <span class="num flex flex-wrap items-center gap-x-2 text-xs">
                    <span v-if="card.residents_count !== null" class="inline-flex items-center gap-1 text-muted">
                      <Users class="size-3.5" aria-hidden="true" />
                      {{ t('shell.residents', card.residents_count) }}
                    </span>
                    <span v-if="card.amount !== null">{{ amountText(card) }}</span>
                    <StatusTag v-if="card.overdue" status="OVERDUE" />
                  </span>
                  <span v-if="card.next_cleaning" class="truncate text-xs text-muted">
                    {{ t('shell.nextCleaning', { duty: card.next_cleaning.duty_name, date: day(card.next_cleaning.assigned_date ?? card.next_cleaning.week_start) }) }}
                  </span>
                </template>
              </span>
            </RouterLink>
          </li>
        </ul>
      </div>
    </template>
  </UiDropdown>
</template>
