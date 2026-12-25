/**
 * Client routes; the paths match the `action_url` of the backend notifications
 * (`/apartments/{id}/billing/{period}`, `/cleaning`, `/expenses`, `/maintenance`, `/waste`).
 * `meta.title`: the i18n key of the browser tab's title (B9 of stage 9).
 */
import { createRouter, createWebHistory, type RouteLocationNormalized } from 'vue-router'

import { i18n } from '@/i18n'
import { usesAny } from '@/navigation'
import { useSessionStore, type Module } from '@/stores/session'

declare module 'vue-router' {
  interface RouteMeta {
    /** Reachable without a session (login, magic link, sign-up). */
    public?: boolean
    /** Only the owner of the apartment. */
    owner?: boolean
    /** Only when the apartment uses any of these modules (stage 13). */
    modules?: readonly Module[]
    /** Only the superuser of the system (the usage statistics, H11 of stage 10). */
    superuser?: boolean
    /** The i18n key of the tab title, shown as `<title> · <app name>`. */
    title?: string
  }
}

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true, title: 'auth.logIn' } },
    { path: '/signup', name: 'signup', component: () => import('@/views/SignupView.vue'), meta: { public: true, title: 'auth.signUpTitle' } },
    { path: '/demo', name: 'demo', component: () => import('@/views/DemoView.vue'), meta: { public: true, title: 'demo.try' } },
    { path: '/install', name: 'install', component: () => import('@/views/InstallView.vue'), meta: { public: true, title: 'install.title' } },
    { path: '/auth/magic', name: 'magic', component: () => import('@/views/MagicView.vue'), meta: { public: true, title: 'auth.logIn' } },
    { path: '/auth/google', name: 'google', component: () => import('@/views/GoogleView.vue'), meta: { public: true, title: 'auth.logIn' } },
    { path: '/auth/delete', name: 'delete-account', component: () => import('@/views/DeleteAccountView.vue'), meta: { public: true, title: 'account.delete' } },
    {
      path: '/',
      component: () => import('@/layouts/AppShell.vue'),
      children: [
        { path: '', name: 'home', component: () => import('@/views/HomeView.vue'), meta: { title: 'shell.apartments' } },
        { path: 'notifications', name: 'notifications', component: () => import('@/views/NotificationsView.vue'), meta: { title: 'notifications.title' } },
        { path: 'user-stats', name: 'usage', component: () => import('@/views/UsageView.vue'), meta: { superuser: true, title: 'usage.title' } },
        {
          path: 'apartments/:apartmentId(\\d+)',
          children: [
            { path: '', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: 'nav.dashboard' } },
            {
              path: 'billing',
              component: () => import('@/views/billing/BillingSection.vue'),
              meta: { modules: ['BILLING'] },
              children: [
                { path: '', name: 'billing', component: () => import('@/views/billing/PeriodsView.vue'), meta: { title: 'nav.billing' } },
                { path: ':periodId(\\d+)', name: 'period', component: () => import('@/views/billing/PeriodView.vue'), meta: { title: 'nav.billing' } },
                { path: 'charts', name: 'charts', component: () => import('@/views/billing/ChartsView.vue'), meta: { title: 'billing.tabs.charts' } },
                { path: 'tariffs', name: 'tariffs', component: () => import('@/views/billing/TariffsView.vue'), meta: { title: 'billing.tabs.tariffs' } },
              ],
            },
            { path: 'expenses', name: 'expenses', component: () => import('@/views/ExpensesView.vue'), meta: { modules: ['EXPENSES'], title: 'nav.expenses' } },
            { path: 'cleaning', name: 'cleaning', component: () => import('@/views/cleaning/CleaningView.vue'), meta: { modules: ['CLEANING'], title: 'nav.cleaning' } },
            { path: 'maintenance', name: 'maintenance', component: () => import('@/views/MaintenanceView.vue'), meta: { modules: ['MAINTENANCE'], title: 'nav.maintenance' } },
            { path: 'waste', name: 'waste', component: () => import('@/views/waste/WasteView.vue'), meta: { modules: ['WASTE'], title: 'nav.waste' } },
            { path: 'reports', name: 'reports', component: () => import('@/views/ReportsView.vue'), meta: { modules: ['BILLING', 'EXPENSES'], title: 'nav.reports' } },
            { path: 'settings', name: 'settings', component: () => import('@/views/settings/SettingsView.vue'), meta: { owner: true, title: 'nav.settings' } },
          ],
        },
        { path: ':pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue'), meta: { title: 'notFound.title' } },
      ],
    },
  ],
})

export function apartmentIdOf(route: RouteLocationNormalized): number | null {
  const raw = route.params.apartmentId
  return typeof raw === 'string' ? Number(raw) : null
}

/** The tab title of the current route in the current language; App.vue calls it again after a
 *  language change. The search engines do not see the app (noindex), people with tabs do. */
export function setTitle(route: Pick<RouteLocationNormalized, 'meta'> = router.currentRoute.value): void {
  const app = useSessionStore().config?.app_name ?? 'Mieszkownik'
  const key = route.meta.title
  document.title = key ? `${i18n.global.t(key)} · ${app}` : app
}

router.beforeEach(async (to) => {
  const session = useSessionStore()
  try {
    await session.load()
  } catch {
    // Server not reachable: the public pages still open (and report it when used)
    return to.meta.public ? true : { name: 'login' }
  }
  if (!to.meta.public && !session.me) return { name: 'login' }
  if ((to.name === 'login' || to.name === 'demo') && session.me) return { name: 'home' }
  if (to.name === 'demo' && !session.config?.allow_demo) return { name: 'login' }
  const id = apartmentIdOf(to)
  const membership = id === null ? null : session.me?.apartments.find((a) => a.id === id)
  if (id !== null && !membership) return { name: 'not-found', params: { pathMatch: to.path.slice(1).split('/') } }
  if (to.meta.owner && !membership?.is_owner) return { name: 'dashboard', params: to.params }
  // A link of a notification to a section switched off since then
  if (!usesAny(membership, to.meta.modules)) return { name: 'dashboard', params: to.params }
  if (to.meta.superuser && !session.me?.is_superuser) return { name: 'home' }
  return true
})

// The apartment changes only once the navigation is done, so the view being left does not
// reload with the new apartment and its own old parameters
router.afterEach((to) => {
  useSessionStore().apartmentId = apartmentIdOf(to)
  setTitle(to)
})
