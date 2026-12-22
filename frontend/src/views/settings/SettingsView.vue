<script setup lang="ts">
/** Owner: the apartment's settings — data and cover, rooms, residents, handing it over. */
import UiAlert from '@/components/ui/UiAlert.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import PageHeader from '@/components/PageHeader.vue'
import { useApartmentStore } from '@/stores/apartment'
import ApartmentForm from '@/views/settings/ApartmentForm.vue'
import RoomsPanel from '@/views/settings/RoomsPanel.vue'
import TenanciesPanel from '@/views/settings/TenanciesPanel.vue'
import TransferPanel from '@/views/settings/TransferPanel.vue'

const { t } = useI18n()
const apartment = useApartmentStore()
const tab = ref<'apartment' | 'rooms' | 'tenants'>('apartment')
const tabs = computed(() => [
  { value: 'apartment', label: t('settings.apartment') },
  { value: 'rooms', label: t('settings.rooms') },
  { value: 'tenants', label: t('settings.tenants') },
])
</script>

<template>
  <section class="flex flex-col gap-4">
    <PageHeader :title="t('nav.settings')" :description="t('pages.settings')" photo="hall">
      <UiSegmented v-model="tab" :options="tabs" :label="t('nav.settings')" />
    </PageHeader>
    <template v-if="tab === 'apartment'">
      <template v-if="apartment.current">
        <!-- After a transfer the payment details are empty: they were the old owner's (K5) -->
        <UiAlert v-if="!apartment.current.bank_account_iban" severity="warn">
          {{ t('settings.paymentDetailsMissing') }}
        </UiAlert>
        <ApartmentForm :apartment="apartment.current" />
        <TransferPanel :apartment-name="apartment.current.name" />
      </template>
      <UiSkeleton v-else height="20rem" />
    </template>
    <RoomsPanel v-else-if="tab === 'rooms'" />
    <TenanciesPanel v-else />
  </section>
</template>
