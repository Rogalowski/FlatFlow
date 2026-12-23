<script setup lang="ts">
/** Writing to the people who run the service: a form that mails the message, and the address for
 *  who prefers their own mail (the only way in the demo, which sends nothing). */
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import { useFeedback } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const emit = defineEmits<{ sent: [] }>()

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()

// The unsent text stays in this tab: the window is often closed (or the page reloaded) to look at
// the problem once more. Written at once: after a send the window goes away with its watchers
const draft = `mieszkownik.contact.${session.me?.id}`
const message = ref(sessionStorage.getItem(draft) ?? '')
watch(message, (text) => (text ? sessionStorage.setItem(draft, text) : sessionStorage.removeItem(draft)), { flush: 'sync' })
const sending = ref(false)
const address = computed(() => session.config?.contact_email ?? '')

async function send() {
  sending.value = true
  try {
    await call(api.POST('/api/contact/', { body: { message: message.value.trim() } }))
    message.value = ''
    feedback.done(t('contact.sent', { email: session.me?.email }))
    emit('sent')
  } catch (error) {
    feedback.fail(error)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <div class="flex flex-col gap-4 text-sm">
    <form v-if="!session.isDemo" class="flex flex-col gap-3" @submit.prevent="send">
      <p class="text-muted">
        {{ t('contact.hint') }}
      </p>
      <label class="flex flex-col gap-1.5 font-medium">
        {{ t('contact.message') }}
        <textarea v-model="message" required maxlength="5000" rows="5" class="field" />
      </label>
      <UiButton type="submit" class="self-end" :loading="sending" :disabled="!message.trim()">
        {{ t('contact.send') }}
      </UiButton>
    </form>
    <p v-if="address">
      {{ t(session.isDemo ? 'contact.demo' : 'contact.byMail') }}
      <a :href="`mailto:${address}`" class="font-medium break-words text-accent underline hover:text-brand">{{ address }}</a>
    </p>
  </div>
</template>
