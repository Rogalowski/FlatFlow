/** vue-i18n with the Polish messages as the schema; English must have the same keys. */
import { createI18n } from 'vue-i18n'

import en from './en.json'
import pl from './pl.json'

export type Locale = 'pl' | 'en'
export const LOCALES: readonly Locale[] = ['pl', 'en']
export type Messages = typeof pl

const STORAGE_KEY = 'flatflow.language'

export function isLocale(value: unknown): value is Locale {
  return value === 'pl' || value === 'en'
}

/** Before login: the language chosen earlier on this device, else Polish. */
export function storedLocale(): Locale {
  const stored = localStorage.getItem(STORAGE_KEY)
  return isLocale(stored) ? stored : 'pl'
}

export const i18n = createI18n<[Messages], Locale, false>({
  legacy: false,
  locale: storedLocale(),
  fallbackLocale: 'pl',
  messages: { pl, en },
})

export function applyLocale(locale: Locale): void {
  i18n.global.locale.value = locale
  localStorage.setItem(STORAGE_KEY, locale)
  document.documentElement.lang = locale
}
