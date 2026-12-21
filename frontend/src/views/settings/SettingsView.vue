<script setup lang="ts">
/** Owner: the apartment's settings — data and cover, rooms, residents. */
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { useApartmentStore } from '@/stores/apartment'
import ApartmentForm from '@/views/settings/ApartmentForm.vue'
import RoomsPanel from '@/views/settings/RoomsPanel.vue'
import TenanciesPanel from '@/views/settings/TenanciesPanel.vue'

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
    <div class="flex flex-wrap items-center gap-3">
      <h1 class="mr-auto text-lg font-semibold text-forest">
        {{ t('nav.settings') }}
      </h1>
      <UiSegmented v-model="tab" :options="tabs" :label="t('nav.settings')" />
    </div>
    <template v-if="tab === 'apartment'">
      <ApartmentForm v-if="apartment.current" :apartment="apartment.current" />
      <UiSkeleton v-else height="20rem" />
    </template>
    <RoomsPanel v-else-if="tab === 'rooms'" />
    <TenanciesPanel v-else />
  </section>
</template>
