<script setup lang="ts">
/** Owner: the apartment's settings — data and cover, rooms, residents, handing it over. A family
 *  has no rooms and no payment details (stage 13). `?tab=` opens one of the tabs. */
import UiAlert from '@/components/ui/UiAlert.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRoute } from 'vue-router'

import PageHeader from '@/components/PageHeader.vue'
import { useApartmentStore } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'
import ApartmentForm from '@/views/settings/ApartmentForm.vue'
import RoomsPanel from '@/views/settings/RoomsPanel.vue'
import TenanciesPanel from '@/views/settings/TenanciesPanel.vue'
import TransferPanel from '@/views/settings/TransferPanel.vue'

const { t } = useI18n()
const apartment = useApartmentStore()
const session = useSessionStore()
const route = useRoute()

type Tab = 'apartment' | 'rooms' | 'tenants'
const tabs = computed<{ value: Tab; label: string }[]>(() => [
  { value: 'apartment', label: t('settings.apartment') },
  ...(session.isFamily ? [] : [{ value: 'rooms' as const, label: t('settings.rooms') }]),
  { value: 'tenants', label: t(session.isFamily ? 'settings.household' : 'settings.tenants') },
])
const wanted = ref<Tab>('apartment')
watch(
  () => route.query.tab,
  (name) => {
    const found = tabs.value.find((x) => x.value === name)
    if (found) wanted.value = found.value
  },
  { immediate: true },
)
/** The chosen tab, unless this apartment does not have it. */
const tab = computed<Tab>({
  get: () => (tabs.value.some((x) => x.value === wanted.value) ? wanted.value : 'apartment'),
  set: (value) => (wanted.value = value),
})
const collects = computed(() => !session.isFamily && session.uses('BILLING'))
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('nav.settings')" :description="t(session.isFamily ? 'pages.family.settings' : 'pages.settings')" photo="hall">
      <UiSegmented v-model="tab" :options="tabs" :label="t('nav.settings')" />
    </PageHeader>
    <template v-if="tab === 'apartment'">
      <template v-if="apartment.current">
        <!-- After a transfer the payment details are empty: they were the old owner's (K5) -->
        <UiAlert v-if="collects && !apartment.current.bank_account_iban" severity="warn">
          {{ t('settings.paymentDetailsMissing') }}
        </UiAlert>
        <ApartmentForm :apartment="apartment.current" />
        <TransferPanel v-if="!session.isDemo" :apartment-name="apartment.current.name" />
      </template>
      <UiSkeleton v-else height="20rem" />
    </template>
    <RoomsPanel v-else-if="tab === 'rooms'" />
    <TenanciesPanel v-else />
  </section>
</template>
