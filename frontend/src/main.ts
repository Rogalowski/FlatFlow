import './styles/main.css'

import { createPinia } from 'pinia'
import { createApp } from 'vue'

import { handleSignedOut } from '@/api/client'
import App from '@/App.vue'
import { i18n } from '@/i18n'
import { router } from '@/router'
import { leaveToLogin } from '@/session-end'
import { watchInstall } from '@/lib/install'
import { pendingLogin } from '@/lib/pending-login'
import { installUsage } from '@/lib/usage'
import { useSessionStore } from '@/stores/session'

document.documentElement.lang = i18n.global.locale.value
watchInstall()
pendingLogin() // an old request (an e-mail address) goes away, whatever page is opened

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(i18n)
app.use(router)

// Session gone (401): back to the login page. Access to one apartment revoked: to the
// remaining apartments, or to the login page when none is left
handleSignedOut(async (problem) => {
  const session = useSessionStore(pinia)
  const expired = session.isDemo ? 'demo' : 'expired'
  if (problem.code === 'access_revoked') await session.refreshMe().catch(() => {})
  if (problem.code === 'access_revoked' && session.me) {
    await router.replace({ name: 'home' })
  } else {
    leaveToLogin(problem.code === 'access_revoked' ? 'revoked' : expired)
  }
})

installUsage(router)
app.mount('#app')
