<script setup lang="ts">
/**
 * One person's bill: the breakdown, the payment progress, the transfer data with "Copy" and the
 * ZBP QR code for what is left, the payments (the owner records and deletes them), the owner's
 * adjustment of the share, and the PDF in Polish or English.
 */
import { FileDown, Trash2 } from '@lucide/vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useConfirm } from '@/lib/confirm'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import CopyField from '@/components/CopyField.vue'
import DecimalInput from '@/components/DecimalInput.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import { isLocale } from '@/i18n'
import { normalize, progress } from '@/lib/decimal'
import { useFeedback } from '@/lib/feedback'
import { day, money, today } from '@/lib/format'
import type { Apartment } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

type Share = Schemas['ShareOut']

const props = defineProps<{ share: Share; period: Schemas['PeriodOut']; apartment: Apartment | null }>()
const emit = defineEmits<{ changed: [] }>()

const { t, locale } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))

const METHODS = ['TRANSFER', 'BLIK', 'CASH', 'OTHER'] as const
const methods = computed(() => METHODS.map((value) => ({ value, label: t(`billing.method.${value}`) })))
const payment = reactive({ amount: '', paid_at: today(), payment_method: 'TRANSFER' as (typeof METHODS)[number], note: '' })
const adjustment = reactive({ manual_adjustment: '', due_date: '', transfer_title: '' })
const qrFailed = ref(false)
const busy = ref(false)

watch(
  () => props.share,
  (share) => {
    payment.amount = share.remaining_amount
    Object.assign(adjustment, {
      manual_adjustment: share.manual_adjustment,
      due_date: share.due_date ?? '',
      transfer_title: share.transfer_title,
    })
    qrFailed.value = false
  },
  { immediate: true },
)

const left = computed(() => normalize(props.share.remaining_amount) !== '0')
const draft = computed(() => props.period.status === 'DRAFT')
const lines = computed(() =>
  props.period.entries.map((entry) => ({
    name: entry.utility_service_name,
    amount: props.share.media_breakdown[String(entry.utility_service_id)] ?? '0.00',
    excluded: props.share.excluded_services.includes(entry.utility_service_id),
  })),
)
const paidPart = computed(() => progress(props.share.amount_paid, props.share.grand_total))
const iban = computed(() => props.apartment?.bank_account_iban ?? '')
const ibanGrouped = computed(() => iban.value.replace(/(.{4})(?=.)/g, '$1 '))
const recipient = computed(() => props.apartment?.bank_recipient_name || props.apartment?.owner_name || '')
/** For pasting into a banking app: the amount with the decimal mark of the language. */
const amountToCopy = computed(() => (lang.value === 'pl' ? props.share.remaining_amount.replace('.', ',') : props.share.remaining_amount))

async function addPayment() {
  busy.value = true
  try {
    await call(
      api.POST('/api/shares/{share_id}/payments/', {
        params: { path: { share_id: props.share.id } },
        body: { ...payment, note: payment.note.trim() },
      }),
    )
    feedback.done()
    emit('changed')
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

function deletePayment(id: number) {
  confirm.require({
    message: t('billing.deletePayment'),
    accept: async () => {
      try {
        await call(api.DELETE('/api/payments/{payment_id}/', { params: { path: { payment_id: id } } }))
        emit('changed')
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}

async function saveShare() {
  const body = {
    ...(draft.value ? { manual_adjustment: adjustment.manual_adjustment || '0' } : {}),
    due_date: adjustment.due_date || null,
    transfer_title: adjustment.transfer_title.trim(),
  }
  try {
    await call(api.PATCH('/api/shares/{share_id}/', { params: { path: { share_id: props.share.id } }, body }))
    feedback.done()
    emit('changed')
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <div class="flex flex-wrap items-center justify-between gap-2">
      <h3 class="text-base font-semibold">
        <PersonBadge :name="share.display_name" :color="share.color_hex" />
      </h3>
      <StatusTag :status="share.payment_status" />
    </div>

    <table class="w-full text-sm">
      <tbody class="divide-y divide-line">
        <tr v-for="line in lines" :key="line.name">
          <td class="py-1.5">
            {{ line.name }}
            <span v-if="line.excluded" class="text-xs text-muted">({{ t('billing.optedOut') }})</span>
          </td>
          <td class="py-1.5 text-right">
            {{ money(line.amount, lang) }}
          </td>
        </tr>
        <tr v-if="period.include_rent || normalize(share.rent_amount) !== '0'">
          <td class="py-1.5">
            {{ t('billing.rent') }}
          </td>
          <td class="py-1.5 text-right">
            {{ money(share.rent_amount, lang) }}
          </td>
        </tr>
        <tr v-if="normalize(share.manual_adjustment) !== '0'">
          <td class="py-1.5">
            {{ t('billing.adjustment') }}
          </td>
          <td class="py-1.5 text-right">
            {{ money(share.manual_adjustment, lang) }}
          </td>
        </tr>
        <tr class="font-semibold">
          <td class="py-2">
            {{ t('billing.total') }}
          </td>
          <td class="py-2 text-right">
            {{ money(share.grand_total, lang) }}
          </td>
        </tr>
      </tbody>
    </table>

    <div>
      <div class="h-2 overflow-hidden rounded-full bg-line">
        <div class="h-full rounded-full bg-sage" :style="{ width: `${paidPart * 100}%` }" />
      </div>
      <p class="num mt-1.5 text-sm text-muted">
        {{ t('billing.paidOf', { paid: money(share.amount_paid, lang), total: money(share.grand_total, lang) }) }}
        · {{ t('billing.dueOn', { date: day(share.due_date) }) }}
      </p>
    </div>

    <div v-if="left && !draft" class="grid gap-4 rounded-lg border border-line p-4 sm:grid-cols-[1fr_auto]">
      <div class="divide-y divide-line">
        <CopyField v-if="iban" :label="t('billing.account')" :value="ibanGrouped" :copy-value="iban" />
        <CopyField v-if="recipient" :label="t('billing.recipient')" :value="recipient" />
        <CopyField v-if="share.transfer_title" :label="t('billing.transferTitle')" :value="share.transfer_title" />
        <CopyField :label="t('billing.amount')" :value="money(share.remaining_amount, lang)" :copy-value="amountToCopy" />
        <CopyField v-if="apartment?.blik_phone" :label="t('billing.blik')" :value="apartment.blik_phone" />
      </div>
      <figure v-if="iban && !qrFailed" class="flex flex-col items-center gap-1">
        <img
          :src="`/api/shares/${share.id}/payment-qr/?v=${share.remaining_amount}`"
          :alt="t('billing.qrAlt')"
          class="size-40"
          @error="qrFailed = true"
        >
        <figcaption class="max-w-40 text-center text-xs text-muted">
          {{ t('billing.scan') }}
        </figcaption>
      </figure>
    </div>

    <div>
      <h4 class="mb-2 text-sm font-semibold">
        {{ t('billing.payments') }}
      </h4>
      <p v-if="!share.payments.length" class="text-sm text-muted">
        {{ t('billing.noPayments') }}
      </p>
      <ul v-else class="divide-y divide-line text-sm">
        <li v-for="p in share.payments" :key="p.id" class="flex items-center gap-3 py-1.5">
          <span class="num w-24">{{ day(p.paid_at) }}</span>
          <span class="num font-medium">{{ money(p.amount, lang) }}</span>
          <span class="text-muted">{{ t(`billing.method.${p.payment_method}`) }}<template v-if="p.note"> · {{ p.note }}</template></span>
          <UiButton v-if="session.isOwner && !draft" variant="danger" size="sm" icon class="ml-auto" :aria-label="t('common.delete')" @click="deletePayment(p.id)">
            <Trash2 class="size-4" />
          </UiButton>
        </li>
      </ul>
      <form
        v-if="session.isOwner && !draft && left"
        class="mt-3 grid gap-2 @lg:grid-cols-2 @lg:items-end @3xl:grid-cols-[8rem_10rem_9rem_1fr_auto]"
        @submit.prevent="addPayment"
      >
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
          <UiSelect v-model="payment.payment_method" :options="methods" />
        </label>
        <label class="flex flex-col gap-1 text-xs text-muted">
          {{ t('billing.note') }}
          <input v-model="payment.note" maxlength="200" class="field">
        </label>
        <UiButton type="submit" :loading="busy">
          {{ t('billing.addPayment') }}
        </UiButton>
      </form>
    </div>

    <form v-if="session.isOwner" class="grid gap-2 rounded-lg bg-canvas p-3 sm:grid-cols-3 sm:items-end" @submit.prevent="saveShare">
      <label v-if="draft" class="flex flex-col gap-1 text-xs text-muted">
        {{ t('billing.adjustment') }}
        <DecimalInput v-model="adjustment.manual_adjustment" signed />
      </label>
      <label class="flex flex-col gap-1 text-xs text-muted">
        {{ t('billing.dueDate') }}
        <input v-model="adjustment.due_date" type="date" class="field">
      </label>
      <label class="flex flex-col gap-1 text-xs text-muted" :class="draft ? '' : 'sm:col-span-2'">
        {{ t('billing.transferTitle') }}
        <input v-model="adjustment.transfer_title" maxlength="140" class="field">
      </label>
      <div class="sm:col-span-3 sm:text-right">
        <UiButton variant="outline" size="sm" type="submit">
          {{ t('billing.saveShare') }}
        </UiButton>
      </div>
    </form>

    <div class="flex flex-wrap items-center gap-2 text-sm">
      <FileDown class="size-4 text-sage" />
      {{ t('billing.pdf') }}
      <a
        v-for="code in ['pl', 'en']"
        :key="code"
        :href="`/api/shares/${share.id}/export-pdf/?lang=${code}`"
        class="rounded-md border border-line px-2 py-0.5 font-semibold text-sage hover:bg-leaf"
      >{{ t(`language.${code}`) }}</a>
    </div>
  </div>
</template>
