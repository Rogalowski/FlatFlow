<script setup lang="ts">
/**
 * Owner: hand the apartment over to another account (K5 of stage 7). The recipient accepts in
 * the notifications; until then the offer can be withdrawn. A new address needs the person.
 */
import { computed, onMounted, reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{ apartmentName: string }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const busy = ref(false)
const form = reactive({ email: '', display_name: '', last_name: '', phone: '', preferred_language: 'pl' as 'pl' | 'en' })
const languages = computed(() => [
  { value: 'pl', label: t('language.name.pl') },
  { value: 'en', label: t('language.name.en') },
])

const offers = useLoad(() => call(api.GET('/api/ownership-transfers/')))
onMounted(offers.reload)
const waiting = computed(() =>
  (offers.data.value ?? []).find((o) => o.apartment_id === session.apartmentId && o.from_user_id === session.me?.id) ?? null,
)

function offer() {
  confirm.require({
    message: t('settings.transferConfirm', { email: form.email.trim(), name: props.apartmentName }),
    accept: async () => {
      busy.value = true
      try {
        const person = {
          ...(form.display_name.trim() ? { display_name: form.display_name.trim() } : {}),
          ...(form.last_name.trim() ? { last_name: form.last_name.trim() } : {}),
          ...(form.phone.trim() ? { phone: form.phone.trim() } : {}),
        }
        await call(
          api.POST('/api/apartments/{apartment_id}/transfer/', {
            params: { path: { apartment_id: session.apartmentId! } },
            body: { email: form.email.trim(), preferred_language: form.preferred_language, ...person },
          }),
        )
        feedback.done(t('settings.transferSent'))
        await offers.reload()
      } catch (error) {
        feedback.fail(error)
      } finally {
        busy.value = false
      }
    },
  })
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
    <form v-else class="grid gap-3 sm:grid-cols-2" @submit.prevent="offer">
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('auth.email') }}
        <input v-model="form.email" type="email" required class="field">
      </label>
      <p class="text-xs text-muted sm:col-span-2">
        {{ t('settings.transferNewHint') }}
      </p>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.displayName') }}
        <input v-model="form.display_name" maxlength="100" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.lastName') }}
        <input v-model="form.last_name" maxlength="100" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('auth.phone') }}
        <input v-model="form.phone" type="tel" maxlength="30" :placeholder="t('auth.phoneHint')" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('language.label') }}
        <UiSelect v-model="form.preferred_language" :options="languages" />
      </label>
      <div class="flex justify-end sm:col-span-2">
        <UiButton type="submit" variant="outline" :loading="busy">
          {{ t('settings.transferSend') }}
        </UiButton>
      </div>
    </form>
  </section>
</template>
