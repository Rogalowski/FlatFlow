<script setup lang="ts">
/**
 * What the owner changes here waits for the code from his mailbox (G16 and G20 of stage 16): opening
 * the dialog sends it with `send`, and only `save` with the code changes anything.
 */
import { ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { ApiFailure } from '@/api/client'
import CodeInput from '@/components/CodeInput.vue'
import UiAlert from '@/components/ui/UiAlert.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { errorMessage } from '@/lib/feedback'
import { useSessionStore } from '@/stores/session'

const props = defineProps<{
  title: string
  why: string
  confirm: string
  send: () => Promise<unknown>
  save: (code: string) => Promise<unknown>
}>()
const visible = defineModel<boolean>('visible', { required: true })

const { t } = useI18n()
const session = useSessionStore()
const code = ref('')
const problem = ref('')
const sent = ref(false)
const sending = ref(false)
const saving = ref(false)

async function ask() {
  sending.value = true
  sent.value = false
  problem.value = ''
  try {
    await props.send()
    sent.value = true
  } catch (error) {
    problem.value = errorMessage(error)
  } finally {
    sending.value = false
  }
}

watch(visible, (open) => {
  if (!open) return
  code.value = ''
  void ask()
}, { immediate: true })

async function submit() {
  saving.value = true
  problem.value = ''
  try {
    await props.save(code.value)
    visible.value = false
  } catch (error) {
    const wrong = error instanceof ApiFailure && error.code === 'invalid_code'
    problem.value = wrong ? t('settings.codeWrong') : errorMessage(error)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <UiDialog v-model:visible="visible" :header="title" width="sm">
    <form class="flex flex-col gap-4" @submit.prevent="submit">
      <p class="text-sm text-pretty">
        {{ why }}
      </p>
      <div class="flex flex-col gap-1.5">
        <label for="mail-code" class="text-sm font-medium">{{ t('auth.code') }}</label>
        <CodeInput id="mail-code" v-model="code" aria-describedby="mail-code-hint" autofocus />
        <p id="mail-code-hint" class="text-sm text-pretty text-muted" role="status">
          {{ sent ? t('settings.codeSent', { email: session.me?.email }) : sending ? t('settings.codeSending') : '' }}
        </p>
      </div>
      <UiAlert v-if="problem" severity="error">
        {{ problem }}
      </UiAlert>
      <div class="flex flex-wrap items-center justify-between gap-2">
        <UiButton variant="ghost" size="sm" :loading="sending" @click="ask">
          {{ t('settings.codeAgain') }}
        </UiButton>
        <UiButton type="submit" :loading="saving">
          {{ confirm }}
        </UiButton>
      </div>
    </form>
  </UiDialog>
</template>
