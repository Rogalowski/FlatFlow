<script setup lang="ts">
/** Cloudflare Turnstile, which keeps bots off the sign-up form (G10 of stage 16). Usually nobody sees it;
 *  a visitor it is not sure about gets a box to tick. Nothing comes from Cloudflare before `start`. */
import { onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'

import { isDark } from '@/lib/theme'

interface Turnstile {
  render(box: HTMLElement, options: Record<string, unknown>): string
  reset(widget: string): void
  remove(widget: string): void
}

const props = defineProps<{ siteKey: string }>()
const { locale } = useI18n()
const box = ref<HTMLElement | null>(null)
const asks = ref(false) // the box to tick is on the page
let widget = ''
let check: Promise<string> | null = null // the check that runs, or its token
let finish: (token: string) => void = () => {}

function load(): Promise<Turnstile> {
  const page = window as Window & { turnstile?: Turnstile; onTurnstile?: () => void }
  return new Promise((resolve, reject) => {
    const ready = () => (page.turnstile ? resolve(page.turnstile) : reject(new Error('no Turnstile')))
    if (page.turnstile) return ready()
    page.onTurnstile = ready
    const script = document.createElement('script')
    script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=onTurnstile'
    // The policy of the page lets in only scripts with its nonce; Turnstile passes it on to its own
    script.nonce = document.querySelector<HTMLMetaElement>('meta[property="csp-nonce"]')?.nonce
    script.onerror = () => {
      script.remove()
      reject(new Error('Turnstile did not load'))
    }
    setTimeout(() => reject(new Error('Turnstile timed out')), 15_000) // a firewall may just drop it
    document.head.append(script)
  })
}

function begin() {
  check = new Promise((resolve) => (finish = resolve))
}

/** No token: the server refuses the form, and the next try starts a new check. */
function fail() {
  finish('')
  check = null
}

/** Run the check while the visitor fills the form in, so that sending it does not have to wait. */
async function start() {
  if (check) return
  begin()
  asks.value = false
  try {
    const turnstile = await load()
    if (widget) return turnstile.reset(widget)
    if (!box.value) return
    widget = turnstile.render(box.value, {
      sitekey: props.siteKey,
      appearance: 'interaction-only',
      size: box.value.clientWidth < 300 ? 'compact' : 'flexible', // it needs 300 px
      theme: isDark.value ? 'dark' : 'light',
      language: locale.value,
      callback(token: string) {
        finish(token)
        check = Promise.resolve(token) // also a new one, when the last has expired
      },
      'before-interactive-callback': () => (asks.value = true),
      'expired-callback': begin, // it fetches the new one by itself
      'error-callback': fail, // its code is in the console of the browser
      'unsupported-callback': fail,
    })
  } catch {
    fail()
  }
}

/** The token for one form, or '' when Cloudflare gives none (blocked, no connection). */
async function take(): Promise<string> {
  void start()
  const token = (await check) ?? ''
  check = null
  return token
}

onBeforeUnmount(() => {
  if (widget) void load().then((turnstile) => turnstile.remove(widget))
})
defineExpose({ start, take })
</script>

<template>
  <!-- An empty box takes no room in the column of the form (its gap is 4) -->
  <div ref="box" :class="{ '-mt-4': !asks }" />
</template>
