/**
 * Client routes; the paths match the `action_url` of the backend notifications
 * (`/apartments/{id}/billing/{period}`, `/cleaning`, `/expenses`, `/maintenance`).
 */
import { createRouter, createWebHistory, type RouteLocationNormalized } from 'vue-router'

import { useSessionStore } from '@/stores/session'

declare module 'vue-router' {
  interface RouteMeta {
    /** Reachable without a session (login, magic link, sign-up). */
    public?: boolean
    /** Only the owner of the apartment. */
    owner?: boolean
  }
}

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { public: true } },
    { path: '/signup', name: 'signup', component: () => import('@/views/SignupView.vue'), meta: { public: true } },
    { path: '/auth/magic', name: 'magic', component: () => import('@/views/MagicView.vue'), meta: { public: true } },
    {
      path: '/',
      component: () => import('@/layouts/AppShell.vue'),
      children: [
        { path: '', name: 'home', component: () => import('@/views/HomeView.vue') },
        {
          path: 'apartments/:apartmentId(\\d+)',
          children: [
            { path: '', name: 'dashboard', component: () => import('@/views/DashboardView.vue') },
            {
              path: 'billing',
              component: () => import('@/views/billing/BillingSection.vue'),
              children: [
                { path: '', name: 'billing', component: () => import('@/views/billing/PeriodsView.vue') },
                { path: ':periodId(\\d+)', name: 'period', component: () => import('@/views/billing/PeriodView.vue') },
                { path: 'charts', name: 'charts', component: () => import('@/views/billing/ChartsView.vue') },
                { path: 'tariffs', name: 'tariffs', component: () => import('@/views/billing/TariffsView.vue') },
              ],
            },
            { path: 'expenses', name: 'expenses', component: () => import('@/views/ExpensesView.vue') },
            { path: 'cleaning', name: 'cleaning', component: () => import('@/views/cleaning/CleaningView.vue') },
            { path: 'maintenance', name: 'maintenance', component: () => import('@/views/MaintenanceView.vue') },
            { path: 'settings', name: 'settings', component: () => import('@/views/settings/SettingsView.vue'), meta: { owner: true } },
          ],
        },
        { path: ':pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue') },
      ],
    },
  ],
})

export function apartmentIdOf(route: RouteLocationNormalized): number | null {
  const raw = route.params.apartmentId
  return typeof raw === 'string' ? Number(raw) : null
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
  if (to.name === 'login' && session.me) return { name: 'home' }
  const id = apartmentIdOf(to)
  const membership = id === null ? null : session.me?.apartments.find((a) => a.id === id)
  if (id !== null && !membership) return { name: 'not-found', params: { pathMatch: to.path.slice(1).split('/') } }
  if (to.meta.owner && !membership?.is_owner) return { name: 'dashboard', params: to.params }
  return true
})

// The apartment changes only once the navigation is done, so the view being left does not
// reload with the new apartment and its own old parameters
router.afterEach((to) => {
  useSessionStore().apartmentId = apartmentIdOf(to)
})
