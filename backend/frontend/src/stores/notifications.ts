/**
 * The bell: the newest notifications and what waits for this user's answer — swap requests and
 * apartment transfer offers (both decided from the bell or the full list).
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { api, call, type Schemas } from '@/api/client'
import { useSessionStore } from '@/stores/session'

export type Notification = Schemas['NotificationOut']
export type Swap = Schemas['SwapOut']
export type Transfer = Schemas['TransferOut']

const SWAP = 'cleaning.cleaningswaprequest'
const TRANSFER = 'apartments.ownershiptransfer'
/** The bell shows the newest few; the rest is in the full list (`/notifications`). */
export const BELL_SIZE = 5

export const useNotificationsStore = defineStore('notifications', () => {
  const session = useSessionStore()
  const items = ref<Notification[]>([])
  const swaps = ref<Swap[]>([])
  const transfers = ref<Transfer[]>([])

  async function load(): Promise<void> {
    const [page] = await Promise.all([
      call(api.GET('/api/notifications/', { params: { query: { page_size: BELL_SIZE } } })),
      loadSwaps(),
    ])
    items.value = page.results
  }

  /** What can be answered: the swap requests and the transfer offers. */
  async function loadSwaps(): Promise<void> {
    const [mySwaps, myTransfers] = await Promise.all([
      call(api.GET('/api/cleaning-swaps/')),
      call(api.GET('/api/ownership-transfers/')),
    ])
    swaps.value = mySwaps
    transfers.value = myTransfers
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

  function pendingTransfer(notification: Notification): Transfer | undefined {
    if (notification.related_object_type !== TRANSFER) return undefined
    return transfers.value.find(
      (t) => t.id === notification.related_object_id && t.status === 'PENDING' && t.to_user_id === session.me?.id,
    )
  }

  /** Does the notification wait for this user's yes / no? */
  function canDecide(notification: Notification): boolean {
    return !!(pendingSwap(notification) ?? pendingTransfer(notification))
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

  /** Answer what the notification asks; an accepted transfer changes the user's apartments.
   * `null`: nothing waits any more (decided elsewhere meanwhile). */
  async function decide(notification: Notification, accept: boolean): Promise<'swap' | 'transfer' | null> {
    const swap = pendingSwap(notification)
    if (swap) {
      await respond(swap, accept)
      return 'swap'
    }
    const transfer = pendingTransfer(notification)
    if (!transfer) return null
    const decided = await call(
      api.POST('/api/ownership-transfers/{transfer_id}/respond/', {
        params: { path: { transfer_id: transfer.id } },
        body: { accept },
      }),
    )
    transfers.value = transfers.value.map((t) => (t.id === decided.id ? decided : t))
    if (accept) await session.refreshMe()
    return 'transfer'
  }

  return { items, swaps, transfers, load, loadSwaps, pendingSwap, pendingTransfer, canDecide, markRead, respond, decide }
})
