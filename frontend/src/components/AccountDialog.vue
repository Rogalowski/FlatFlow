<script setup lang="ts">
/** User panel ("Moje konto"): display name, preferred language and unique 20-color palette picker. */
import { Check, Lock } from '@lucide/vue'
import { computed, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import ChannelsPanel from '@/components/ChannelsPanel.vue'
import ContactPanel from '@/components/ContactPanel.vue'
import DeleteAccountPanel from '@/components/DeleteAccountPanel.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import RolesPanel from '@/components/RolesPanel.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiSegmented from '@/components/ui/UiSegmented.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { LOCALES, type Locale } from '@/i18n'
import { useFeedback } from '@/lib/feedback'
import { applyUserTheme } from '@/lib/theme'
import { useSessionStore } from '@/stores/session'

type ColorOption = Schemas['UserColorOut']

const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()

const options = ref<ColorOption[]>([])
const loading = ref(false)
const saving = ref(false)

const form = reactive({
  display_name: '',
  last_name: '',
  phone: '',
  preferred_language: 'pl' as Locale,
  color_hex: '#29754C',
  theme_from_color: false,
})

const languages = computed(() =>
  LOCALES.map((value) => ({ value, label: t(`language.name.${value}`) })),
)
const takenOptions = computed(() => options.value.filter((o) => o.taken_by))

async function loadColors() {
  loading.value = true
  try {
    options.value = await call(api.GET('/api/auth/colors/'))
  } catch (error) {
    feedback.fail(error)
  } finally {
    loading.value = false
  }
}

watch(visible, (open) => {
  if (!open) {
    applyUserTheme(session.me?.color_hex, session.me?.theme_from_color ?? false)
    return
  }
  if (!session.me) return
  Object.assign(form, {
    display_name: session.me.display_name,
    last_name: session.me.last_name,
    phone: session.me.phone,
    preferred_language: (session.me.preferred_language === 'en' ? 'en' : 'pl') as Locale,
    color_hex: session.me.color_hex,
    theme_from_color: session.me.theme_from_color,
  })
  void loadColors()
})

watch(
  () => [visible.value, form.color_hex, form.theme_from_color] as const,
  ([open, color, enabled]) => {
    if (open) applyUserTheme(color, enabled)
  },
)

async function save() {
  saving.value = true
  try {
    await session.updateProfile({
      display_name: form.display_name.trim(),
      // only sent when typed in: an empty field stays as it is (older accounts, K9)
      ...(form.last_name.trim() ? { last_name: form.last_name.trim() } : {}),
      ...(form.phone.trim() ? { phone: form.phone.trim() } : {}),
      preferred_language: form.preferred_language,
      // only a new one: a colour outside the palette must not block saving the rest
      ...(form.color_hex !== session.me?.color_hex ? { color_hex: form.color_hex } : {}),
      theme_from_color: form.theme_from_color,
    })
    visible.value = false
    feedback.done()
  } catch (error) {
    feedback.fail(error)
    await loadColors()
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="t('account.title')" width="md">
    <form class="flex flex-col gap-4" @submit.prevent="save">
      <div v-if="session.me" class="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-canvas px-3 py-2 text-sm">
        <PersonBadge :name="form.display_name.trim() || session.me.display_name" :color="form.color_hex" bold />
        <span class="truncate text-xs text-muted">{{ session.me.email }}</span>
      </div>
      <RolesPanel />

      <label class="flex flex-col gap-1.5 text-sm font-medium">
        {{ t('account.displayName') }}
        <input v-model="form.display_name" required maxlength="100" class="field">
      </label>
      <div class="grid gap-4 sm:grid-cols-2">
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.lastName') }}
          <input v-model="form.last_name" maxlength="100" autocomplete="family-name" class="field">
        </label>
        <label class="flex flex-col gap-1.5 text-sm font-medium">
          {{ t('auth.phone') }}
          <input v-model="form.phone" type="tel" maxlength="30" autocomplete="tel" :placeholder="t('auth.phoneHint')" class="field">
        </label>
        <p class="-mt-2 text-xs text-muted sm:col-span-2">
          {{ t('account.privateHint') }}
        </p>
      </div>

      <div class="flex flex-col gap-1.5">
        <span class="text-sm font-medium">{{ t('account.language') }}</span>
        <UiSegmented v-model="form.preferred_language" :options="languages" :label="t('account.language')" />
      </div>

      <fieldset class="flex flex-col gap-2">
        <legend class="text-sm font-medium">
          {{ t('account.color') }}
        </legend>
        <p class="text-xs text-muted">
          {{ t('account.colorHint') }}
        </p>

        <UiSkeleton v-if="loading && !options.length" height="5.5rem" />
        <div v-else class="grid grid-cols-5 gap-2.5 pt-1">
          <button
            v-for="opt in options"
            :key="opt.color_hex"
            type="button"
            :disabled="Boolean(opt.taken_by)"
            class="relative flex h-10 items-center justify-center rounded-lg border border-ink/15 transition-transform focus:outline-none focus-visible:ring-2 focus-visible:ring-brand ring-offset-surface focus-visible:ring-offset-2"
            :class="[
              opt.taken_by ? 'cursor-not-allowed opacity-35' : 'cursor-pointer hover:scale-105',
              form.color_hex === opt.color_hex ? 'ring-2 ring-brand ring-offset-2' : '',
            ]"
            :style="{ backgroundColor: opt.color_hex }"
            :title="opt.taken_by ? t('account.colorTakenBy', { name: opt.taken_by }) : opt.color_hex"
            :aria-label="opt.taken_by ? t('account.colorTakenBy', { name: opt.taken_by }) : opt.color_hex"
            :aria-pressed="form.color_hex === opt.color_hex"
            @click="form.color_hex = opt.color_hex"
          >
            <Check v-if="form.color_hex === opt.color_hex" class="size-5 text-white drop-shadow-sm" aria-hidden="true" />
            <Lock v-else-if="opt.taken_by" class="size-4 text-white drop-shadow-sm" aria-hidden="true" />
          </button>
        </div>

        <div v-if="takenOptions.length" class="flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 text-xs text-muted">
          <span>{{ t('account.takenLegend') }}</span>
          <PersonBadge
            v-for="opt in takenOptions"
            :key="opt.color_hex"
            :name="opt.taken_by!"
            :color="opt.color_hex"
          />
        </div>
      </fieldset>

      <label class="flex cursor-pointer items-start gap-3 rounded-lg border border-line bg-canvas/60 px-3 py-2.5 text-sm">
        <input
          v-model="form.theme_from_color"
          type="checkbox"
          class="mt-0.5 size-4 shrink-0 cursor-pointer rounded border-line accent-brand"
        >
        <span class="flex flex-col gap-0.5">
          <span class="font-medium leading-snug">{{ t('account.themeFromColor') }}</span>
          <span class="text-xs text-muted">{{ t('account.themeFromColorHint') }}</span>
        </span>
      </label>

      <div class="flex justify-end gap-2 pt-1">
        <UiButton variant="ghost" @click="visible = false">
          {{ t('common.cancel') }}
        </UiButton>
        <UiButton type="submit" :loading="saving" :disabled="!form.display_name.trim()">
          {{ t('common.save') }}
        </UiButton>
      </div>
    </form>
    <p v-if="session.isDemo" class="mt-5 border-t border-line pt-4 text-sm text-muted">
      {{ t('demo.account') }}
    </p>
    <template v-else>
      <div class="mt-5 border-t border-line pt-4">
        <ChannelsPanel />
      </div>
      <div class="mt-5 border-t border-line pt-4">
        <h3 class="mb-1.5 text-sm font-medium">
          {{ t('contact.title') }}
        </h3>
        <ContactPanel />
      </div>
      <div class="mt-5 border-t border-line pt-4">
        <DeleteAccountPanel />
      </div>
    </template>
  </UiDialog>
</template>
