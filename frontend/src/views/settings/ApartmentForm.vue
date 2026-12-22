<script setup lang="ts">
/** The apartment's data: name and address, cover (photo or one of 3 themes), bank data, terms. */
import UiButton from '@/components/ui/UiButton.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import CoverArt from '@/components/CoverArt.vue'
import { useFeedback } from '@/lib/feedback'
import { useApartmentStore, type Apartment } from '@/stores/apartment'
import { useSessionStore } from '@/stores/session'

const THEMES = ['MODERN_TOWER', 'FOREST_HOUSE', 'LOFT'] as const
const MODES = ['BY_MONTH_DAYS', 'ANNUAL_DAILY_RATE'] as const
/** What residents see of the others' bills (R1 of stage 8). */
const SEES = ['NONE', 'SHARES', 'SHARES_AND_RENTS'] as const

const props = defineProps<{ apartment: Apartment }>()
const { t } = useI18n()
const session = useSessionStore()
const store = useApartmentStore()
const feedback = useFeedback()
const busy = ref(false)
const uploading = ref(false)
const modes = computed(() => MODES.map((value) => ({ value, label: t(`settings.proration.${value}`) })))
const form = reactive({
  name: '',
  address: '',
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

async function save() {
  busy.value = true
  try {
    const body = {
      ...form,
      name: form.name.trim(),
      bank_account_iban: form.bank_account_iban.replace(/\s+/g, '').toUpperCase(),
      // A cleared number field gives null, which these fields do not accept
      billing_day: form.billing_day ?? props.apartment.billing_day,
      default_payment_due_days: form.default_payment_due_days ?? props.apartment.default_payment_due_days,
    }
    store.set(await call(api.PATCH('/api/apartments/{apartment_id}/', { params: { path: path.value }, body })))
    await session.refreshMe()
    feedback.done()
  } catch (error) {
    feedback.fail(error)
  } finally {
    busy.value = false
  }
}

async function upload(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  if (!file) return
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
    ;(event.target as HTMLInputElement).value = ''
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
          :class="form.theme_preset === theme ? 'border-forest' : 'border-line'"
          @click="form.theme_preset = theme"
        >
          <span class="block h-20"><CoverArt :theme="theme" /></span>
          <span class="block px-3 py-1.5 text-sm font-medium">{{ t(`settings.theme.${theme}`) }}</span>
        </button>
      </div>
      <div class="flex flex-wrap items-center gap-3 text-sm">
        <img v-if="apartment.cover_image_url" :src="apartment.cover_image_url" alt="" class="h-16 w-28 rounded-md object-cover">
        <label class="cursor-pointer rounded-md border border-line px-3 py-1.5 font-medium text-sage hover:bg-leaf">
          {{ uploading ? t('common.loading') : t('settings.uploadPhoto') }}
          <input type="file" accept="image/jpeg,image/png,image/webp" class="hidden" @change="upload">
        </label>
        <UiButton v-if="apartment.cover_image_url" variant="danger" size="sm" @click="removeCover">
          {{ t('settings.removePhoto') }}
        </UiButton>
        <span class="text-xs text-muted">{{ t('settings.photoHint') }}</span>
      </div>
    </section>

    <section class="card grid gap-4 p-5 sm:grid-cols-2">
      <h2 class="font-semibold sm:col-span-2">
        {{ t('settings.payments') }}
      </h2>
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
        <input v-model="form.blik_phone" maxlength="16" type="tel" class="field">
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
        {{ t('settings.billingDay') }}
        <UiNumber v-model="form.billing_day" :min="1" :max="28" />
      </label>
      <label class="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
        {{ t('settings.prorationLabel') }}
        <UiSelect v-model="form.rent_proration_mode" :options="modes" />
      </label>
    </section>

    <fieldset class="card flex flex-col gap-3 p-5">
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
      <UiButton type="submit" :loading="busy">
        {{ t('common.save') }}
      </UiButton>
    </div>
  </form>
</template>
