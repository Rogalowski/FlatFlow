<script setup lang="ts">
/**
 * "Delete my account" in "My account" (K6 of stage 7): what has to happen first, then a mailed
 * link that confirms it. The history stays under the first name; logging in ends.
 */
import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call } from '@/api/client'
import UiButton from '@/components/ui/UiButton.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { useLoad } from '@/lib/useLoad'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const session = useSessionStore()
const feedback = useFeedback()
const confirm = useConfirm()
const sent = ref(false)
const busy = ref(false)
const state = useLoad(() => call(api.GET('/api/auth/me/deletion/')))
onMounted(state.reload)
const blockers = computed(() => state.data.value?.blockers ?? [])

function ask() {
  confirm.require({
    message: t('account.deleteConfirm'),
    accept: async () => {
      busy.value = true
      try {
        await call(api.POST('/api/auth/me/delete-request/'))
        sent.value = true
      } catch (error) {
        feedback.fail(error)
        await state.reload()
      } finally {
        busy.value = false
      }
    },
  })
}
</script>

<template>
  <section class="flex flex-col gap-2">
    <h3 class="text-sm font-medium text-alert">
      {{ t('account.delete') }}
    </h3>
    <p class="text-xs text-muted">
      {{ t('account.deleteHint') }}
    </p>
    <ul v-if="blockers.length" class="flex flex-col gap-1 rounded-lg bg-warn-tint p-3 text-sm">
      <li v-for="b in blockers" :key="b.code">
        {{ t(`errors.${b.code}`) }}<template v-if="b.apartments.length">
          ({{ b.apartments.join(', ') }})
        </template>
      </li>
    </ul>
    <p v-if="sent" class="text-sm text-sage">
      {{ t('account.deleteSent', { email: session.me?.email }) }}
    </p>
    <UiButton v-else variant="danger" size="sm" class="self-start" :disabled="!state.data.value || blockers.length > 0" :loading="busy" @click="ask">
      {{ t('account.deleteButton') }}
    </UiButton>
  </section>
</template>
