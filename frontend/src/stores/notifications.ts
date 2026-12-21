/** The bell: the newest notifications and the swap requests waiting for this user's answer. */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { api, call, type Schemas } from '@/api/client'
import { useSessionStore } from '@/stores/session'

export type Notification = Schemas['NotificationOut']
export type Swap = Schemas['SwapOut']

const SWAP = 'cleaning.cleaningswaprequest'

export const useNotificationsStore = defineStore('notifications', () => {
  const session = useSessionStore()
  const items = ref<Notification[]>([])
  const swaps = ref<Swap[]>([])

  async function load(): Promise<void> {
    const [notifications, requests] = await Promise.all([
      call(api.GET('/api/notifications/')),
      call(api.GET('/api/cleaning-swaps/')),
    ])
    items.value = notifications
    swaps.value = requests
  }

  /** The swap a notification asks this user to decide, while it is still waiting. */
  function pendingSwap(notification: Notification): Swap | undefined {
    if (notification.related_object_type !== SWAP) return undefined
    return swaps.value.find(
      (swap) =>
        swap.id === notification.related_object_id &&
        swap.status === 'PENDING' &&
        swap.target_user.id === session.me?.id,
    )
  }

  async function markRead(ids: number[] | null): Promise<void> {
    await call(api.POST('/api/notifications/mark-read/', { body: { ids } }))
    const now = new Date().toISOString()
    for (const item of items.value) {
      if (ids === null || ids.includes(item.id)) {
        item.is_read = true
        item.read_at ??= now
      }
    }
    await session.refreshMe()
  }

  async function respond(swap: Swap, accept: boolean): Promise<void> {
    const decided = await call(
      api.POST('/api/cleaning-swaps/{swap_id}/respond/', {
        params: { path: { swap_id: swap.id } },
        body: { accept },
      }),
    )
    swaps.value = swaps.value.map((s) => (s.id === decided.id ? decided : s))
  }

  return { items, swaps, load, pendingSwap, markRead, respond }
})
