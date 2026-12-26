<script setup lang="ts">
/** The apartment's data: name and address, who it is for and its modules (stage 13), cover (photo
 *  or one of 3 themes); outside a family also the bank data and the terms. */
import UiButton from '@/components/ui/UiButton.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, ApiFailure, call, type Schemas } from '@/api/client'
import CoverArt from '@/components/CoverArt.vue'
import KindFields from '@/components/KindFields.vue'
import PhoneInput from '@/components/PhoneInput.vue'
import { useFeedback } from '@/lib/feedback'
import { useApartmentStore, type Apartment } from '@/stores/apartment'
import { useSessionStore, type Kind, type Module } from '@/stores/session'
import MailCodeDialog from '@/views/settings/MailCodeDialog.vue'

const THEMES = ['MODERN_TOWER', 'FOREST_HOUSE', 'LOFT'] as const
const MODES = ['BY_MONTH_DAYS', 'ANNUAL_DAILY_RATE'] as const
/** What residents see of the others' bills (R1 of stage 8). */
const SEES = ['NONE', 'SHARES', 'SHARES_AND_RENTS'] as const
/** The server's limit of a photo (`COVER_IMAGE_MAX_BYTES`). */
const PHOTO_MAX_BYTES = 5 * 1024 * 1024

const props = defineProps<{ apartment: Apartment }>()
const { t } = useI18n()
const session = useSessionStore()
const store = useApartmentStore()
const feedback = useFeedback()
const busy = ref(false)
const uploading = ref(false)
/** What waits for the code from the mail: the server asks for one with new payment details. */
const waiting = ref<Schemas['ApartmentPatch']>({})
const asking = ref(false)
const modes = computed(() => MODES.map((value) => ({ value, label: t(`settings.proration.${value}`) })))
const form = reactive({
  name: '',
  address: '',
  kind: 'RENTAL' as Kind,
  modules: [] as Module[],
  billing_day: 2 as number | null,
  default_payment_due_days: 7 as number | null,
  rent_proration_mode: 'BY_MONTH_DAYS' as (typeof MODES)[number],
  theme_preset: 'MODERN_TOWER' as (typeof THEMES)[number],
  bank_account_iban: '',
  bank_recipient_name: '',
  blik_phone: '',
  transfer_title_template: '',
  residents_see: 'NONE' as (typeof SEES)[number],
})

watch(
  () => props.apartment,
  (a) =>
    Object.assign(form, {
      name: a.name,
      address: a.address,
      kind: a.kind,
      modules: [...a.modules],
      billing_day: a.billing_day,
      default_payment_due_days: a.default_payment_due_days,
      rent_proration_mode: a.rent_proration_mode,
      theme_preset: a.theme_preset,
      bank_account_iban: a.bank_account_iban,
      bank_recipient_name: a.bank_recipient_name,
      blik_phone: a.blik_phone,
      transfer_title_template: a.transfer_title_template,
      residents_see: a.residents_see,
    }),
  { immediate: true },
)

const path = computed(() => ({ apartment_id: session.apartmentId! }))
const bills = computed(() => form.modules.includes('BILLING'))
/** Payments, rents and what residents see of each other: not in a family, nor without bills. */
const payments = computed(() => bills.value && form.kind !== 'FAMILY')
/** What a change of the kind takes away, said before it is saved. */
const consequence = computed(() => {
  if (form.kind === props.apartment.kind) return ''
  if (form.kind === 'FAMILY') return t('kinds.toFamily')
  return form.kind === 'RENTAL' ? t('kinds.toRental') : ''
})

async function saved(apartment: Apartment) {
  store.set(apartment)
  try {
    await session.refreshMe()
    feedback.done()
  } catch (error) {
    feedback.fail(error)
  }
}

const patch = (body: Schemas['ApartmentPatch']) =>
  call(api.PATCH('/api/apartments/{apartment_id}/', { params: { path: path.value }, body }))

function sendCode() {
  const { bank_account_iban, bank_recipient_name, blik_phone } = waiting.value
  const body = { bank_account_iban, bank_recipient_name, blik_phone }
  return call(api.POST('/api/apartments/{apartment_id}/payment-code/', { params: { path: path.value }, body }))
}

const saveWithCode = async (payment_code: string) => saved(await patch({ ...waiting.value, payment_code }))

async function save() {
  if (!form.modules.length) return
  busy.value = true
  try {
    const { bank_account_iban, bank_recipient_name, blik_phone, transfer_title_template } = payments.value ? form : props.apartment
    waiting.value = {
      ...form,
      name: form.name.trim(),
      // Typed, then hidden by another kind: a mistake there would stop the save out of sight
      bank_account_iban: bank_account_iban.replace(/\s+/g, '').toUpperCase(),
      bank_recipient_name,
      blik_phone,
      transfer_title_template,
      // A cleared number field gives null, which these fields do not accept
      billing_day: form.billing_day ?? props.apartment.billing_day,
      default_payment_due_days: form.default_payment_due_days ?? props.apartment.default_payment_due_days,
    }
    await saved(await patch(waiting.value))
  } catch (error) {
    if (error instanceof ApiFailure && error.code === 'payment_code_required') asking.value = true
    else feedback.fail(error)
  } finally {
    busy.value = false
  }
}

async function upload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  // Said here: the server refuses a big file without reading it, which may look like a lost connection
  if (file.size > PHOTO_MAX_BYTES) {
    feedback.fail(new ApiFailure(413, 'image_too_large', ''))
    input.value = ''
    return
  }
  const data = new FormData()
  data.append('file', file)
  uploading.value = true
  try {
    store.set(
      await call(
        api.POST('/api/apartments/{apartment_id}/cover/', {
          params: { path: path.value },
          body: data as unknown as { file: string },
        }),
      ),
    )
  } catch (error) {
    feedback.fail(error)
  } finally {
    uploading.value = false
    input.value = ''
  }
}

async function removeCover() {
  try {
    store.set(await call(api.DELETE('/api/apartments/{apartment_id}/cover/', { params: { path: path.value } })))
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <form class="flex flex-col gap-6" @submit.prevent="save">
    <section class="card grid gap-4 p-5 sm:grid-cols-2">
      <h2 class="font-semibold sm:col-span-2">
        {{ t('settings.apartment') }}
      </h2>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('shell.apartmentName') }}
        <input v-model="form.name" required maxlength="120" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('shell.apartmentAddress') }}
        <input v-model="form.address" maxlength="255" class="field">
      </label>
    </section>

    <section class="card flex flex-col gap-5 p-5">
      <KindFields v-model:kind="form.kind" v-model:modules="form.modules" />
      <p v-if="consequence" class="rounded-lg bg-warn-tint px-3 py-2 text-sm" role="status">
        {{ consequence }}
      </p>
      <label v-if="bills" class="flex max-w-60 flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.billingDay') }}
        <UiNumber v-model="form.billing_day" :min="1" :max="28" />
      </label>
    </section>

    <section class="card flex flex-col gap-4 p-5">
      <h2 class="font-semibold">
        {{ t('settings.cover') }}
      </h2>
      <div class="grid gap-3 sm:grid-cols-3">
        <button
          v-for="theme in THEMES"
          :key="theme"
          type="button"
          class="overflow-hidden rounded-lg border-2 text-left"
          :class="form.theme_preset === theme ? 'border-brand' : 'border-line'"
          @click="form.theme_preset = theme"
        >
          <span class="block h-20"><CoverArt :theme="theme" /></span>
          <span class="block px-3 py-1.5 text-sm font-medium">{{ t(`settings.theme.${theme}`) }}</span>
        </button>
      </div>
      <p v-if="session.isDemo" class="text-xs text-muted">
        {{ t('demo.photo') }}
      </p>
      <div v-else class="flex flex-wrap items-center gap-3 text-sm">
        <img v-if="apartment.cover_image_url" :src="apartment.cover_image_url" alt="" class="h-16 w-28 rounded-md object-cover">
        <label class="cursor-pointer rounded-md border border-line px-3 py-1.5 font-medium text-accent hover:bg-tint">
          {{ uploading ? t('common.loading') : t('settings.uploadPhoto') }}
          <input type="file" accept="image/jpeg,image/png,image/webp" class="hidden" @change="upload">
        </label>
        <UiButton v-if="apartment.cover_image_url" variant="danger" size="sm" @click="removeCover">
          {{ t('settings.removePhoto') }}
        </UiButton>
        <span class="text-xs text-muted">{{ t('settings.photoHint') }}</span>
      </div>
    </section>

    <section v-if="payments" class="card grid gap-4 p-5 sm:grid-cols-2">
      <div class="sm:col-span-2">
        <h2 class="font-semibold">
          {{ t('settings.payments') }}
        </h2>
        <p v-if="!session.isDemo" class="mt-1 text-sm text-pretty text-muted">
          {{ t('settings.paymentsHint') }}
        </p>
      </div>
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('billing.account') }}
        <input v-model="form.bank_account_iban" maxlength="40" :placeholder="t('settings.ibanHint')" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.recipient') }}
        <input v-model="form.bank_recipient_name" maxlength="140" class="field">
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('billing.blik') }}
        <PhoneInput v-model="form.blik_phone" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('settings.titleTemplate') }}
        <input v-model="form.transfer_title_template" maxlength="140" class="field">
        <span class="text-xs font-normal text-muted">{{ t('settings.titleHint') }}</span>
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.dueDays') }}
        <UiNumber v-model="form.default_payment_due_days" :min="0" :max="60" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('settings.prorationLabel') }}
        <UiSelect v-model="form.rent_proration_mode" :options="modes" />
      </label>
    </section>

    <fieldset v-if="payments" class="card flex flex-col gap-3 p-5">
      <legend class="sr-only">
        {{ t('settings.privacy') }}
      </legend>
      <h2 class="font-semibold" aria-hidden="true">
        {{ t('settings.privacy') }}
      </h2>
      <label v-for="option in SEES" :key="option" class="flex items-start gap-2 text-sm">
        <input v-model="form.residents_see" type="radio" name="residents_see" :value="option" class="check mt-0.5">
        <span>
          <span class="block font-medium">{{ t(`settings.residentsSee.${option}`) }}</span>
          <span class="block text-muted">{{ t(`settings.residentsSeeHint.${option}`) }}</span>
        </span>
      </label>
    </fieldset>

    <div class="text-right">
      <UiButton type="submit" :loading="busy" :disabled="!form.modules.length">
        {{ t('common.save') }}
      </UiButton>
    </div>
  </form>
  <MailCodeDialog
    v-model:visible="asking"
    :title="t('settings.paymentCodeTitle')"
    :why="t('settings.paymentCodeWhy')"
    :confirm="t('settings.paymentCodeSave')"
    :send="sendCode"
    :save="saveWithCode"
  />
</template>
