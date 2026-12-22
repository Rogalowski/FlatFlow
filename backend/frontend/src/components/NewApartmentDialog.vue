<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()
const feedback = useFeedback()
const name = ref('')
const address = ref('')
const busy = ref(false)

async function create() {
  busy.value = true
  try {
    const apartment = await call(
      api.POST('/api/apartments/', { body: { name: name.value.trim(), address: address.value.trim() } }),
    )
    await session.refreshMe()
    visible.value = false
    name.value = ''
    address.value = ''
    await router.push({ name: 'settings', params: { apartmentId: apartment.id } })
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('shell.newApartment')" width="sm">
    <form class="flex flex-col gap-4" @submit.prevent="create">
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('shell.apartmentName') }}
        <input v-model="name" class="field" required maxlength="120" autofocus>
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('shell.apartmentAddress') }}
        <input v-model="address" class="field" maxlength="255">
      </label>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy">
          {{ t('shell.create') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
