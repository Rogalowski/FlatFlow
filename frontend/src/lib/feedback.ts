/** Toast messages for the outcome of an action; API errors are translated by their `code`. */
import { ApiFailure } from '@/api/client'
import { i18n } from '@/i18n'
import { useOverlayStore } from '@/stores/overlays'

export function errorMessage(error: unknown): string {
  const { t, te } = i18n.global
  const key = `errors.${error instanceof ApiFailure ? error.code : 'generic'}`
  return te(key) ? t(key) : t('errors.generic')
}

export function useFeedback() {
  const overlays = useOverlayStore()
  return {
    /** An error of an action: an API failure (translated) or a ready message. */
    fail(error: unknown): void {
      overlays.toast('error', typeof error === 'string' ? error : errorMessage(error), 6000)
    },
    done(message: string = i18n.global.t('common.saved')): void {
      overlays.toast('success', message, 2500)
    },
  }
}
