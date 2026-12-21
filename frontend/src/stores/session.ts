/** Who is logged in (`/api/auth/me/`), the public config and the apartment being viewed. */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { ApiFailure, api, call, type Schemas } from '@/api/client'
import { applyLocale, isLocale, type Locale } from '@/i18n'
import { applyUserTheme } from '@/lib/theme'

export type Me = Schemas['MeOut']
export type Membership = Schemas['MembershipOut']

export const useSessionStore = defineStore('session', () => {
  const config = ref<Schemas['ConfigOut'] | null>(null)
  const me = ref<Me | null>(null)
  const loaded = ref(false)
  const apartmentId = ref<number | null>(null)
  const profileVersion = ref(0)

  const membership = computed<Membership | null>(
    () => me.value?.apartments.find((a) => a.id === apartmentId.value) ?? null,
  )
  const isOwner = computed(() => membership.value?.is_owner ?? false)
  /** D12/D13 of stage 1: staff and existing owners may create apartments. */
  const canCreateApartment = computed(
    () => !!me.value && (me.value.is_staff || me.value.apartments.some((a) => a.is_owner)),
  )

  async function refreshMe(): Promise<void> {
    try {
      me.value = await call(api.GET('/api/auth/me/'))
    } catch (error) {
      if (error instanceof ApiFailure && (error.status === 401 || error.status === 403)) {
        me.value = null
        applyUserTheme(null, false)
        return
      }
      throw error
    }
    if (isLocale(me.value.preferred_language)) applyLocale(me.value.preferred_language)
    applyUserTheme(me.value.color_hex, me.value.theme_from_color)
  }

  /** Once per page load, before the first route: the config (and CSRF cookie) and `me`. */
  async function load(): Promise<void> {
    if (loaded.value) return
    config.value = await call(api.GET('/api/config/'))
    await refreshMe()
    loaded.value = true
  }

  async function updateProfile(body: Schemas['MePatch']): Promise<Me> {
    const updated = await call(api.PATCH('/api/auth/me/', { body }))
    me.value = updated
    if (isLocale(updated.preferred_language)) applyLocale(updated.preferred_language)
    applyUserTheme(updated.color_hex, updated.theme_from_color)
    profileVersion.value += 1
    return updated
  }

  async function setLanguage(locale: Locale): Promise<void> {
    applyLocale(locale)
    if (me.value) await updateProfile({ preferred_language: locale })
  }

  async function logout(): Promise<void> {
    await call(api.POST('/api/auth/logout/'))
    me.value = null
    applyUserTheme(null, false)
  }

  return {
    config,
    me,
    loaded,
    apartmentId,
    profileVersion,
    membership,
    isOwner,
    canCreateApartment,
    load,
    refreshMe,
    updateProfile,
    setLanguage,
    logout,
  }
})
