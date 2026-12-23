<script setup lang="ts">
/** Who runs the apartment records a payment of one share: on the bill and on the dashboard. */
import { reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import DecimalInput from '@/components/DecimalInput.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useFeedback } from '@/lib/feedback'
import { today } from '@/lib/format'

/** `onSaved` is a prop, not an event: a form closed while it was saving emits nothing any more, and
 *  the button waits until the new amounts are there, so nobody pays the same twice. */
const props = defineProps<{ shareId: number; remaining: string; onSaved: (shareId: number) => unknown }>()

const { t } = useI18n()
const feedback = useFeedback()

const METHODS = ['TRANSFER', 'BLIK', 'CASH', 'OTHER'] as const
const payment = reactive({ amount: '', paid_at: today(), payment_method: 'TRANSFER' as (typeof METHODS)[number], note: '' })
const busy = ref(false)

watch(() => [props.shareId, props.remaining], () => (payment.amount = props.remaining), { immediate: true })

async function save() {
  const shareId = props.shareId
  busy.value = true
  try {
    await call(
      api.POST('/api/shares/{share_id}/payments/', {
        params: { path: { share_id: shareId } },
        body: { ...payment, note: payment.note.trim() },
      }),
    )
    feedback.done()
    await props.onSaved(shareId)
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form class="grid gap-2" @submit.prevent="save">
    <label class="flex flex-col gap-1 text-xs text-muted">
      {{ t('billing.amount') }}
      <DecimalInput v-model="payment.amount" required />
    </label>
    <label class="flex flex-col gap-1 text-xs text-muted">
      {{ t('billing.paidAt') }}
      <input v-model="payment.paid_at" type="date" required class="field">
    </label>
    <label class="flex flex-col gap-1 text-xs text-muted">
      {{ t('billing.methodLabel') }}
      <UiSelect v-model="payment.payment_method" :options="METHODS.map((value) => ({ value, label: t(`billing.method.${value}`) }))" />
    </label>
    <label class="flex flex-col gap-1 text-xs text-muted">
      {{ t('billing.note') }}
      <input v-model="payment.note" maxlength="200" class="field">
    </label>
    <UiButton type="submit" :loading="busy">
      {{ t('billing.addPayment') }}
    </UiButton>
  </form>
</template>
