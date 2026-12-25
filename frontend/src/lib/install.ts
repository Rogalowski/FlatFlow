/**
 * Installing the app on this device (stage 15). Chrome and Edge announce that they can do it
 * (`beforeinstallprompt`) and open their own window from our button; the other browsers, all of them
 * on an iPhone, only let the person do it by hand.
 */
import { computed, ref, shallowRef } from 'vue'

interface InstallEvent extends Event {
  prompt: () => Promise<{ outcome: 'accepted' | 'dismissed' }>
}

export type Device = 'android' | 'ios' | 'computer'

const offer = shallowRef<InstallEvent | null>(null)
/** The browser can install the app right now. */
export const canInstall = computed(() => offer.value !== null)
/** Installed a moment ago, on this page. */
export const justInstalled = ref(false)
/** This window is the installed app. */
export const isInstalledApp = ref(false)

/** Before the app starts: the event comes once, soon after the page has loaded. */
export function watchInstall(): void {
  // Changes too: after the installation Chrome moves the open tab into the window of the app
  const standalone = window.matchMedia('(display-mode: standalone)')
  isInstalledApp.value = standalone.matches
  standalone.addEventListener('change', () => (isInstalledApp.value = standalone.matches))
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault() // our button instead of the browser's own bar
    offer.value = event as InstallEvent
  })
  window.addEventListener('appinstalled', () => {
    offer.value = null
    justInstalled.value = true
  })
}

/** The window of the browser. It opens once per event: after a refusal the instructions stay. */
export async function install(): Promise<void> {
  const event = offer.value
  offer.value = null
  await event?.prompt()
}

export function deviceOf(agent = navigator.userAgent, touchPoints = navigator.maxTouchPoints): Device {
  if (/Android/.test(agent)) return 'android'
  // An iPad introduces itself as a Mac; a Mac has no touch screen
  if (/iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && touchPoints > 1)) return 'ios'
  return 'computer'
}
