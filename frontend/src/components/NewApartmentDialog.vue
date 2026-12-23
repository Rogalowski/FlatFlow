<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call } from '@/api/client'
import KindFields from '@/components/KindFields.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { useFeedback } from '@/lib/feedback'
import { MODULES } from '@/navigation'
import { useSessionStore, type Kind, type Module } from '@/stores/session'

const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()
const feedback = useFeedback()
const every = (): Module[] => MODULES.map((m) => m.value)
const name = ref('')
const address = ref('')
const kind = ref<Kind>('FAMILY')
const modules = ref<Module[]>(every())
const busy = ref(false)

async function create() {
  if (!modules.value.length) return
  busy.value = true
  try {
    const apartment = await call(
      api.POST('/api/apartments/', {
        body: { name: name.value.trim(), address: address.value.trim(), kind: kind.value, modules: modules.value },
      }),
    )
    await session.refreshMe()
    visible.value = false
    name.value = ''
    address.value = ''
    kind.value = 'FAMILY'
    modules.value = every()
    // Next step: the rooms and payment details of a rental; elsewhere the people of the home
    const query = apartment.kind === 'RENTAL' ? {} : { tab: 'tenants' }
    await router.push({ name: 'settings', params: { apartmentId: apartment.id }, query })
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('shell.newApartment')" width="md">
    <form class="flex flex-col gap-5" @submit.prevent="create">
      <KindFields v-model:kind="kind" v-model:modules="modules" />
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('shell.apartmentName') }}
        <input v-model="name" class="field" required maxlength="120">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        <span>{{ t('shell.apartmentAddress') }} <span class="font-normal text-muted">({{ t('common.optional') }})</span></span>
        <input v-model="address" class="field" maxlength="255" autocomplete="street-address">
      </label>
      <div class="flex justify-end gap-2">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="busy" :disabled="!modules.length">
          {{ t('shell.create') }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
