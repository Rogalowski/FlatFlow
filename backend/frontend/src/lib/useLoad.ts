/**
 * Data loaded by a view: the value, whether it is loading, the error and a reload function.
 * Only the newest request counts: an answer that arrives after a later reload is dropped (fast
 * switching of months, years or apartments).
 */
import { ref, shallowRef, type Ref } from 'vue'

export function useLoad<T>(load: () => Promise<T>) {
  const data = shallowRef<T>() as Ref<T | undefined>
  const loading = ref(false)
  const error = shallowRef<unknown>(null)
  let latest = 0

  async function reload(): Promise<void> {
    const mine = ++latest
    loading.value = true
    error.value = null
    try {
      const value = await load()
      if (mine === latest) data.value = value
    } catch (problem) {
      if (mine === latest) error.value = problem
    } finally {
      if (mine === latest) loading.value = false
    }
  }

  return { data, loading, error, reload }
}
