<script setup lang="ts">
/**
 * Owner: hand the apartment over to another account (K5 of stage 7). The recipient accepts in
 * the notifications; until then the offer can be withdrawn. The name is for a new account. The
 * offer goes out with the code from the owner's mail (G20 of stage 16).
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useFeedback } from '@/lib/feedback'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'
import MailCodeDialog from '@/views/settings/MailCodeDialog.vue'

defineProps<{ apartmentName: string }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const asking = ref(false)
const form = reactive({ email: '', display_name: '', preferred_language: 'pl' as 'pl' | 'en' })
const languages = computed(() => [
  { value: 'pl', label: t('language.name.pl') },
  { value: 'en', label: t('language.name.en') },
])

const offers = useLoad(() => call(api.GET('/api/ownership-transfers/')))
onMounted(offers.reload)
const waiting = computed(() =>
  (offers.data.value ?? []).find((o) => o.apartment_id === session.apartmentId && o.from_user_id === session.me?.id) ?? null,
)

const params = computed(() => ({ path: { apartment_id: session.apartmentId! } }))
const email = computed(() => form.email.trim())

const sendCode = () =>
  call(api.POST('/api/apartments/{apartment_id}/transfer-code/', { params: params.value, body: { email: email.value } }))

async function offer(code: string) {
  const body = { email: email.value, display_name: form.display_name.trim(), preferred_language: form.preferred_language, code }
  await call(api.POST('/api/apartments/{apartment_id}/transfer/', { params: params.value, body }))
  feedback.done(t('settings.transferSent'))
  await offers.reload()
}

async function withdraw(id: number) {
  try {
    await call(api.POST('/api/ownership-transfers/{transfer_id}/cancel/', { params: { path: { transfer_id: id } } }))
    await offers.reload()
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <section class="card flex flex-col gap-3 p-5">
    <h2 class="font-semibold">
      {{ t('settings.transfer') }}
    </h2>
    <p class="text-sm text-muted">
      {{ t('settings.transferHint') }}
    </p>
    <div v-if="waiting" class="flex flex-wrap items-center gap-2 rounded-lg bg-warn-tint px-3 py-2 text-sm">
      <span class="mr-auto">{{ t('settings.transferWaiting', { name: waiting.to_name }) }}</span>
      <UiButton size="sm" variant="outline" @click="withdraw(waiting.id)">
        {{ t('settings.transferWithdraw') }}
      </UiButton>
    </div>
    <form v-else class="grid gap-3 sm:grid-cols-2" @submit.prevent="asking = true">
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('auth.email') }}
        <input v-model="form.email" type="email" required class="field">
      </label>
      <p class="text-xs text-muted sm:col-span-2">
        {{ t('settings.transferNewHint') }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.displayName') }}
        <input v-model="form.display_name" required maxlength="100" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('language.label') }}
        <UiSelect v-model="form.preferred_language" :options="languages" />
      </label>
      <div class="flex justify-end sm:col-span-2">
        <UiButton type="submit" variant="outline">
          {{ t('settings.transferSend') }}
        </UiButton>
      </div>
    </form>
    <MailCodeDialog
      v-model:visible="asking"
      :title="t('settings.transferCodeTitle')"
      :why="t('settings.transferConfirm', { email, name: apartmentName })"
      :confirm="t('settings.transferSend')"
      :send="sendCode"
      :save="offer"
    />
  </section>
</template>
