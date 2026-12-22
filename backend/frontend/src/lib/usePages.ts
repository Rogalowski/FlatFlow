/**
 * Cursor pages of a list (notifications, the change log): `more()` appends the next page,
 * `reset()` starts again (another filter). As in `useLoad`, an answer that arrives after a reset
 * is dropped.
 */
import { ref, shallowRef, type Ref } from 'vue'

import { nextCursor } from '@/api/client'

export interface Page<T> {
  results: T[]
  next?: string | null
}

export function usePages<T>(fetchPage: (cursor: string | null) => Promise<Page<T>>) {
  const items = ref([]) as Ref<T[]>
  const loading = ref(false)
  const error = shallowRef<unknown>(null)
  const finished = ref(false)
  let cursor: string | null = null
  let generation = 0

  async function more(): Promise<void> {
    if (loading.value || finished.value) return
    const mine = generation
    loading.value = true
    error.value = null
    try {
      const page = await fetchPage(cursor)
      if (mine !== generation) return
      items.value = [...items.value, ...page.results]
      cursor = nextCursor(page.next)
      finished.value = cursor === null
    } catch (problem) {
      if (mine === generation) error.value = problem
    } finally {
      if (mine === generation) loading.value = false
    }
  }

  function reset(): Promise<void> {
    generation += 1
    items.value = []
    cursor = null
    finished.value = false
    loading.value = false
    error.value = null
    return more()
  }

  return { items, loading, error, finished, more, reset }
}
