<script setup lang="ts">
/** All notifications of the user, loaded page by page while scrolling (the bell shows 5). */
import { onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import { api, call } from '@/api/client'
import EmptyState from '@/components/EmptyState.vue'
import LoadMore from '@/components/LoadMore.vue'
import NotificationItem from '@/components/NotificationItem.vue'
import PageHeader from '@/components/PageHeader.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { errorMessage, useFeedback } from '@/lib/feedback'
import { usePages } from '@/lib/usePages'
import { useNotificationsStore, type Notification } from '@/stores/notifications'
import { useSessionStore } from '@/stores/session'

const PAGE_SIZE = 20

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()
const store = useNotificationsStore()
const feedback = useFeedback()
const unreadOnly = ref(false)

const pages = usePages((cursor) =>
  call(
    api.GET('/api/notifications/', {
      params: { query: { page_size: PAGE_SIZE, unread_only: unreadOnly.value, ...(cursor ? { cursor } : {}) } },
    }),
  ),
)

onMounted(() => {
  void pages.reset()
  store.loadSwaps().catch(feedback.fail)
})
watch(unreadOnly, () => void pages.reset())

/** Read on the server, then here (the bell keeps its own copy of the newest few). */
async function markRead(ids: number[] | null): Promise<void> {
  await store.markRead(ids)
  const now = new Date().toISOString()
  for (const item of pages.items.value) {
    if (ids === null || ids.includes(item.id)) {
      item.is_read = true
      item.read_at ??= now
    }
  }
}

async function open(item: Notification) {
  try {
    if (!item.is_read) await markRead([item.id])
  } catch (error) {
    feedback.fail(error)
  }
  if (item.action_url) await router.push(item.action_url)
}

async function decide(item: Notification, accept: boolean) {
  if (!store.canDecide(item)) return
  try {
    const kind = await store.decide(item, accept)
    if (!kind) return
    if (!item.is_read) await markRead([item.id])
    feedback.done(t(`notifications.${kind}${accept ? 'Accepted' : 'Rejected'}`))
  } catch (error) {
    feedback.fail(error)
    await store.loadSwaps().catch(() => undefined)
  }
}

async function readAll() {
  try {
    await markRead(null)
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <section class="mx-auto flex w-full max-w-2xl flex-col gap-4">
    <PageHeader :title="t('notifications.title')" :description="t('pages.notifications')" photo="armchair">
      <label class="flex items-center gap-2 text-sm">
        <input v-model="unreadOnly" type="checkbox" class="check">
        {{ t('notifications.unreadOnly') }}
      </label>
      <UiButton v-if="session.me?.unread_notifications" variant="outline" @click="readAll">
        {{ t('notifications.markAllRead') }}
      </UiButton>
    </PageHeader>

    <div class="card p-2">
      <p v-if="!pages.items.value.length && pages.loading.value" class="py-6 text-center text-sm text-muted">
        {{ t('common.loading') }}
      </p>
      <EmptyState v-else-if="!pages.items.value.length && pages.finished.value" :title="t('notifications.empty')" />
      <ul class="divide-y divide-line">
        <NotificationItem
          v-for="item in pages.items.value"
          :key="item.id"
          :item="item"
          @open="open(item)"
          @decide="(accept) => decide(item, accept)"
        />
      </ul>
      <p v-if="pages.error.value" class="px-2 pt-2 text-sm text-alert">
        {{ errorMessage(pages.error.value) }}
      </p>
      <LoadMore :loading="pages.loading.value" :finished="pages.finished.value" :failed="!!pages.error.value" @more="pages.more" />
    </div>
  </section>
</template>
