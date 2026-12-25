/** Mount a component with the app's plugins (Pinia, i18n, a memory router). */
import { mount, type ComponentMountingOptions } from '@vue/test-utils'
import { createPinia, setActivePinia, type Pinia } from 'pinia'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

import { i18n } from '@/i18n'

/** A fresh, active Pinia (stores can be filled before mounting). */
export function freshPinia(): Pinia {
  const pinia = createPinia()
  setActivePinia(pinia)
  return pinia
}

const blank = { template: '<div />' }

/** `at`: the path the router is on, e.g. `/apartments/1/billing/3` for `route.params`. */
export async function mountApp<C extends Component>(
  component: C,
  options: ComponentMountingOptions<C> = {},
  pinia = freshPinia(),
  at = '/',
) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/apartments/:apartmentId/billing/:periodId', name: 'period', component: blank },
      { path: '/notifications', name: 'notifications', component: blank },
      { path: '/user-stats', name: 'usage', component: blank },
      ...['home', 'login', 'signup', 'demo', 'install'].map((name) => ({ path: `/${name}`, name, component: blank })),
      ...['billing', 'charts', 'tariffs', 'expenses', 'cleaning', 'maintenance', 'waste', 'reports', 'settings', 'dashboard'].map((name) => ({
        path: `/apartments/:apartmentId/${name}`,
        name,
        component: blank,
      })),
      { path: '/:any(.*)*', name: 'any', component: blank },
    ],
  })
  await router.push(at)
  i18n.global.locale.value = 'pl'
  return mount(component, {
    ...options,
    global: {
      plugins: [pinia, i18n, router],
    },
  } as ComponentMountingOptions<C>)
}

/** Let pending promises (API answers) settle. */
export async function settle(): Promise<void> {
  for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve, 0))
}
