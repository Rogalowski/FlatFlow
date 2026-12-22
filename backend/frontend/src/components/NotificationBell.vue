<script setup lang="ts">
import { Bell } from '@lucide/vue'
import { computed, ref, useTemplateRef } from 'vue'
import { useI18n } from 'vue-i18n'
import { useRouter } from 'vue-router'

import NotificationItem from '@/components/NotificationItem.vue'
import UiButton from '@/components/ui/UiButton.vue'
import UiDropdown from '@/components/ui/UiDropdown.vue'
import { useFeedback } from '@/lib/feedback'
import { useNotificationsStore, type Notification } from '@/stores/notifications'
import { useSessionStore } from '@/stores/session'

const { t } = useI18n()
const router = useRouter()
const session = useSessionStore()
const store = useNotificationsStore()
const feedback = useFeedback()
const panel = useTemplateRef<InstanceType<typeof UiDropdown>>('panel')
const loading = ref(false)

const unread = computed(() => session.me?.unread_notifications ?? 0)

/** The list is loaded each time the panel opens. */
async function opened() {
  loading.value = true
  try {
    await store.load()
  } catch (error) {
    feedback.fail(error)
  } finally {
    loading.value = false
  }
}

async function open(item: Notification) {
  panel.value?.close()
  try {
    if (!item.is_read) await store.markRead([item.id])
  } catch (error) {
    feedback.fail(error)
  }
  if (item.action_url) await router.push(item.action_url)
}

async function decide(item: Notification, accept: boolean) {
  try {
    const kind = await store.decide(item, accept)
    if (!kind) return
    if (!item.is_read) await store.markRead([item.id])
    feedback.done(t(`notifications.${kind}${accept ? 'Accepted' : 'Rejected'}`))
  } catch (error) {
    feedback.fail(error)
    await store.load()
  }
}

async function readAll() {
  try {
    await store.markRead(null)
  } catch (error) {
    feedback.fail(error)
  }
}
</script>

<template>
  <UiDropdown ref="panel" @open="opened">
    <template #trigger="{ toggle, open: isOpen }">
      <button
        type="button"
        class="relative rounded-full p-2 text-forest hover:bg-leaf"
        :aria-label="t('notifications.title')"
        :aria-expanded="isOpen"
        @click="toggle"
      >
        <Bell class="size-5" />
        <span
          v-if="unread"
          class="absolute -top-0.5 -right-0.5 min-w-5 rounded-full bg-alert px-1 text-center text-[11px] leading-5 font-semibold text-white"
          :aria-label="t('notifications.unread', { count: unread })"
        >{{ unread > 99 ? '99+' : unread }}</span>
      </button>
    </template>
    <div class="w-[min(24rem,calc(100vw-2rem))] p-2">
      <div class="mb-2 flex items-center justify-between gap-2">
        <h2 class="font-semibold text-forest">
          {{ t('notifications.title') }}
        </h2>
        <UiButton v-if="unread" variant="ghost" size="sm" @click="readAll">
          {{ t('notifications.markAllRead') }}
        </UiButton>
      </div>
      <p v-if="loading && !store.items.length" class="py-6 text-center text-sm text-muted">
        {{ t('common.loading') }}
      </p>
      <p v-else-if="!store.items.length" class="py-6 text-center text-sm text-muted">
        {{ t('notifications.empty') }}
      </p>
      <ul v-else class="max-h-[60vh] divide-y divide-line overflow-y-auto">
        <NotificationItem
          v-for="item in store.items"
          :key="item.id"
          :item="item"
          @open="open(item)"
          @decide="(accept) => decide(item, accept)"
        />
      </ul>
      <div class="mt-1 border-t border-line pt-2 text-center">
        <RouterLink :to="{ name: 'notifications' }" class="text-sm font-medium text-sage hover:underline" @click="panel?.close()">
          {{ t('notifications.showAll') }}
        </RouterLink>
      </div>
    </div>
  </UiDropdown>
</template>
