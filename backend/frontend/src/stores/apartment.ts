/** The apartment being viewed (`/api/apartments/{id}/`): cover, bank data, settings. */
import { defineStore } from 'pinia'
import { shallowRef } from 'vue'

import { api, call, type Schemas } from '@/api/client'

export type Apartment = Schemas['ApartmentOut']

export const useApartmentStore = defineStore('apartment', () => {
  const current = shallowRef<Apartment | null>(null)
  let wanted: number | null = null

  /** Only the answer for the apartment asked for last is kept (no bank data of another one). */
  async function load(id: number): Promise<void> {
    wanted = id
    if (current.value?.id !== id) current.value = null
    const apartment = await call(
      api.GET('/api/apartments/{apartment_id}/', { params: { path: { apartment_id: id } } }),
    )
    if (wanted === id) current.value = apartment
  }

  function set(apartment: Apartment): void {
    if (apartment.id === wanted) current.value = apartment
  }

  function clear(): void {
    wanted = null
    current.value = null
  }

  return { current, load, set, clear }
})
