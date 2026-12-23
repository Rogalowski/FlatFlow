/** Chart.js draws on a canvas, which inherits neither the font nor the colours of the page. A view
 *  with a chart takes `chartColors` from here and draws the chart anew when the theme changes
 *  (`:key="chartKey"`). */
import { Chart } from 'chart.js'
import { computed, watch } from 'vue'

import { isDark } from '@/lib/theme'

Chart.defaults.font.family = getComputedStyle(document.body).fontFamily
Chart.defaults.font.size = 13

/** `years`: one colour per year, checked for colour-blind readers in this order (`POINTS` repeats
 *  the difference as a shape). */
const LIGHT = {
  text: '#705860',
  grid: '#ecdfe0',
  strong: '#93304f',
  years: ['#a8325a', '#2f7fd6', '#b87a00', '#1c8a5a', '#7a4fc0'],
}
const DARK: typeof LIGHT = {
  text: '#cdafb7',
  grid: '#47303a',
  strong: '#ffa9c1',
  years: ['#e0708f', '#4f95e0', '#bf8d16', '#3fa673', '#9d7be0'],
}
export const POINTS = ['circle', 'rect', 'triangle', 'rectRot', 'star'] as const

export const chartColors = computed(() => (isDark.value ? DARK : LIGHT))
export const chartKey = computed(() => (isDark.value ? 'dark' : 'light'))

watch(
  chartColors,
  (colors) => {
    Chart.defaults.color = colors.text
    Chart.defaults.borderColor = colors.grid
  },
  { immediate: true, flush: 'sync' },
)
