<script setup lang="ts">
/**
 * "Notifications" in "My account": which important notifications also go by e-mail and, once
 * connected, Telegram. In-App always gets everything. Saved at once (K1–K3 of stage 7).
 */
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

type Channels = Schemas['ChannelsOut']
type Category = Schemas['Category']
type Channel = 'email' | 'telegram' | 'whatsapp'

/** Expenses carry no important events (no e-mail spam, spec), so they are not offered. */
const CATEGORIES: Category[] = ['BILLS', 'CLEANING', 'MAINTENANCE', 'WASTE', 'ACCOUNT']

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const saving = ref(false)
const linking = ref(false)
const opened = ref(false)
const data = useLoad(() => call(api.GET('/api/notifications/settings/')))
onMounted(data.reload)

const channels = computed<Channel[]>(() => [
  'email',
  ...(data.data.value?.telegram_connected ? (['telegram'] as const) : []),
  ...(data.data.value?.whatsapp_connected ? (['whatsapp'] as const) : []),
])

const whatsapp = reactive({ phone: '', apikey: '' })
watch(
  () => session.me?.phone,
  (phone) => {
    if (!whatsapp.phone) whatsapp.phone = phone ?? ''
  },
  { immediate: true },
)

async function saveWhatsapp() {
  linking.value = true
  try {
    data.data.value = await call(api.PUT('/api/notifications/whatsapp/', { body: { phone: whatsapp.phone.trim(), apikey: whatsapp.apikey.trim() } }))
    whatsapp.apikey = ''
    feedback.done(t('channels.whatsappSaved'))
  } catch (error) {
    feedback.fail(error)
  } finally {
    linking.value = false
  }
}

async function testWhatsapp() {
  linking.value = true
  try {
    await call(api.POST('/api/notifications/whatsapp/test/'))
    feedback.done(t('channels.whatsappTested'))
  } catch (error) {
    feedback.fail(error)
  } finally {
    linking.value = false
  }
}

function disconnectWhatsapp() {
  confirm.require({
    message: t('channels.whatsappDisconnectConfirm'),
    accept: async () => {
      try {
        data.data.value = await call(api.DELETE('/api/notifications/whatsapp/'))
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}

function on(settings: Channels, channel: Channel, category: Category): boolean {
  return settings[`${channel}_categories`].includes(category)
}

async function toggle(channel: Channel, category: Category, enabled: boolean) {
  const settings = data.data.value
  if (!settings) return
  const now = settings[`${channel}_categories`].filter((c) => c !== category)
  saving.value = true
  try {
    data.data.value = await call(
      api.PATCH('/api/notifications/settings/', { body: { [`${channel}_categories`]: enabled ? [...now, category] : now } }),
    )
  } catch (error) {
    feedback.fail(error)
    await data.reload()
  } finally {
    saving.value = false
  }
}

/** The bot link opens Telegram; "Start" there connects the chat, "Check" here confirms it. */
async function connectTelegram() {
  linking.value = true
  try {
    const { url } = await call(api.POST('/api/notifications/telegram/link/'))
    window.open(url, '_blank', 'noopener')
    opened.value = true
  } catch (error) {
    feedback.fail(error)
  } finally {
    linking.value = false
  }
}

async function checkTelegram() {
  linking.value = true
  try {
    data.data.value = await call(api.POST('/api/notifications/telegram/check/'))
    if (data.data.value.telegram_connected) {
      opened.value = false
      feedback.done(t('channels.telegramConnected'))
    } else {
      feedback.fail(t('channels.telegramNotYet'))
    }
  } catch (error) {
    feedback.fail(error)
  } finally {
    linking.value = false
  }
}

function disconnectTelegram() {
  confirm.require({
    message: t('channels.telegramDisconnectConfirm'),
    accept: async () => {
      try {
        data.data.value = await call(api.DELETE('/api/notifications/telegram/'))
      } catch (error) {
        feedback.fail(error)
      }
    },
  })
}
</script>

<template>
  <fieldset class="flex flex-col gap-2">
    <legend class="text-sm font-medium">
      {{ t('channels.title') }}
    </legend>
    <p class="text-xs text-muted">
      {{ t('channels.hint') }}
    </p>
    <UiSkeleton v-if="!data.data.value" height="7rem" />
    <template v-else>
      <table class="w-full text-sm">
        <thead class="text-left text-xs text-muted">
          <tr>
            <th class="py-1 font-medium" />
            <th v-for="c in channels" :key="c" class="py-1 text-center font-medium">
              {{ t(`channels.channel.${c}`) }}
            </th>
          </tr>
        </thead>
        <tbody class="divide-y divide-line">
          <tr v-for="category in CATEGORIES" :key="category">
            <td class="py-1.5">
              {{ t(`channels.category.${category}`) }}
            </td>
            <td v-for="c in channels" :key="c" class="py-1.5 text-center">
              <input
                type="checkbox"
                class="check"
                :checked="on(data.data.value, c, category)"
                :disabled="saving"
                :aria-label="`${t(`channels.category.${category}`)}: ${t(`channels.channel.${c}`)}`"
                @change="toggle(c, category, ($event.target as HTMLInputElement).checked)"
              >
            </td>
          </tr>
        </tbody>
      </table>

      <p v-if="data.data.value.telegram_available || data.data.value.whatsapp_available" class="mt-2 text-xs text-muted">
        {{ t('channels.outside') }}
      </p>
      <div v-if="data.data.value.telegram_available" class="flex flex-wrap items-center gap-2 rounded-lg border border-line p-3 text-sm">
        <span class="mr-auto font-medium">{{ t('channels.channel.telegram') }}</span>
        <template v-if="data.data.value.telegram_connected">
          <span class="text-ok">{{ t('channels.connected') }}</span>
          <UiButton size="sm" variant="ghost" @click="disconnectTelegram">
            {{ t('channels.disconnect') }}
          </UiButton>
        </template>
        <template v-else>
          <UiButton size="sm" variant="outline" :loading="linking && !opened" @click="connectTelegram">
            {{ t('channels.telegramConnect') }}
          </UiButton>
          <UiButton v-if="opened" size="sm" :loading="linking" @click="checkTelegram">
            {{ t('channels.check') }}
          </UiButton>
          <p v-if="opened" class="w-full text-xs text-muted">
            {{ t('channels.telegramHint') }}
          </p>
        </template>
      </div>

      <div v-if="data.data.value.whatsapp_available" class="flex flex-col gap-2 rounded-lg border border-line p-3 text-sm">
        <div class="flex flex-wrap items-center gap-2">
          <span class="mr-auto font-medium">{{ t('channels.channel.whatsapp') }}</span>
          <template v-if="data.data.value.whatsapp_connected">
            <span class="text-ok">{{ t('channels.whatsappConnected', { digits: data.data.value.whatsapp_hint }) }}</span>
            <UiButton size="sm" variant="outline" :loading="linking" @click="testWhatsapp">
              {{ t('channels.whatsappTest') }}
            </UiButton>
            <UiButton size="sm" variant="ghost" @click="disconnectWhatsapp">
              {{ t('channels.disconnect') }}
            </UiButton>
          </template>
        </div>
        <form v-if="!data.data.value.whatsapp_connected" class="grid gap-2 sm:grid-cols-[1fr_1fr_auto]" @submit.prevent="saveWhatsapp">
          <p class="text-xs text-muted sm:col-span-3">
            {{ t('channels.whatsappHint') }}
          </p>
          <input v-model="whatsapp.phone" type="tel" required maxlength="30" :aria-label="t('auth.phone')" :placeholder="t('auth.phoneHint')" class="field">
          <input v-model="whatsapp.apikey" type="password" required maxlength="64" autocomplete="off" :aria-label="t('channels.whatsappKey')" :placeholder="t('channels.whatsappKey')" class="field">
          <UiButton type="submit" size="sm" :loading="linking">
            {{ t('common.save') }}
          </UiButton>
        </form>
      </div>
    </template>
  </fieldset>
</template>
