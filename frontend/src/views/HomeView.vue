<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import NewApartmentDialog from '@/components/NewApartmentDialog.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { room } from '@/lib/rooms'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()
const creating = ref(false)

// Straight to the first apartment; this page only shows when there is none
onMounted(() => {
  const first = session.me?.apartments[0]
  if (first) void router.replace({ name: 'dashboard', params: { apartmentId: first.id } })
})
</script>

<template>
  <section v-if="!session.me?.apartments.length" class="card mx-auto mt-10 max-w-lg overflow-hidden pb-8 text-center">
    <img :src="room('empty')" alt="" width="480" height="320" class="quarter-br h-52 w-full object-cover object-[50%_70%]">
    <h1 class="mt-6 px-8 text-xl font-bold text-balance text-forest">
      {{ t('shell.noApartments') }}
    </h1>
    <p class="mt-2 px-8 text-sm text-muted">
      {{ t('shell.noApartmentsHint') }}
    </p>
    <UiButton v-if="session.canCreateApartment" class="mt-6" @click="creating = true">
      {{ t('shell.newApartment') }}
    </UiButton>
    <NewApartmentDialog v-model:visible="creating" />
  </section>
</template>
