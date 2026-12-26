import { afterEach, describe, expect, it } from 'vitest'

import css from '@/styles/main.css?raw'

import { chartColors } from './chart'
import { USER_THEME_CSS_VARS, applyUserTheme, deriveUserTheme, setDark, textOn } from './theme'

const PALETTE = [
  '#29754C',
  '#2D72C9',
  '#D96F37',
  '#8756BF',
  '#CA4540',
  '#389BB0',
  '#BA8B25',
  '#D25589',
  '#7A7782',
  '#3EA25B',
  '#5D62B2',
  '#8B9C33',
  '#AC465E',
  '#8C5E46',
  '#8D538C',
  '#2E7393',
  '#B85EB6',
  '#208780',
  '#AC6A1F',
  '#727330',
]

/** The windows of the logo (`BrandMark.vue`). */
const WINDOW = '#ffd75e'

function luminance(hex: string): number {
  const n = (i: number) => {
    const s = Number.parseInt(hex.slice(i, i + 2), 16) / 255
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * n(1) + 0.7152 * n(3) + 0.0722 * n(5)
}

function contrast(a: string, b: string): number {
  const l1 = luminance(a)
  const l2 = luminance(b)
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)
}

/** The colours of main.css: `@theme` (light) with the values of the dark theme over them. */
function tokens(theme: 'light' | 'dark'): Record<string, string> {
  const block = (start: string) => css.slice(css.indexOf(start), css.indexOf('}', css.indexOf(start)))
  const read = (text: string) => Object.fromEntries([...text.matchAll(/(--color-[\w-]+): (#[0-9a-f]{6});/g)].map((m) => [m[1]!, m[2]!]))
  const light = read(block('@theme {'))
  return theme === 'light' ? light : { ...light, ...read(block(":root[data-theme='dark'] {")) }
}

describe('the tokens of the two themes', () => {
  it.each(['light', 'dark'] as const)('keep text readable: %s', (theme) => {
    const c = tokens(theme)
    const pairs = [
      ...['ink', 'muted', 'brand', 'accent', 'ok', 'warn', 'alert'].flatMap((text) => ['surface', 'canvas'].map((on) => [text, on])),
      ['ink', 'tint'], ['muted', 'tint'], ['brand', 'tint'], ['accent', 'tint'],
      ['ok', 'ok-tint'], ['warn', 'warn-tint'], ['ink', 'warn-tint'], ['alert', 'alert-tint'],
      ['on-fill', 'brand'], ['on-fill', 'accent'], ['on-fill', 'alert'],
    ] as [string, string][]
    for (const [text, on] of pairs) {
      expect(contrast(c[`--color-${text}`]!, c[`--color-${on}`]!), `${text} on ${on}`).toBeGreaterThanOrEqual(4.5)
    }
    for (const section of ['expenses', 'cleaning', 'maintenance', 'waste']) {
      expect(contrast(c['--color-on-tone']!, c[`--color-tone-${section}`]!), section).toBeGreaterThanOrEqual(4.5)
      // The light theme takes the background and the text of a tile from the tone
      if (theme === 'dark') expect(contrast(c['--color-on-tile']!, c[`--color-tile-${section}`]!), section).toBeGreaterThanOrEqual(4.5)
    }
    expect(contrast(c['--color-tone-billing']!, c['--color-strong']!)).toBeGreaterThanOrEqual(4.5)
    expect(contrast('#ffffff', c['--color-band']!)).toBeGreaterThanOrEqual(7) // the text on it is also 80% white
    // The left home of the logo: its yellow window and the background
    for (const beside of [WINDOW, c['--color-surface']!, c['--color-canvas']!]) expect(contrast(c['--color-mark']!, beside)).toBeGreaterThanOrEqual(3)
  })

  it.each(['light', 'dark'] as const)('show the colour of every person: %s', (theme) => {
    for (const hex of PALETTE) expect(contrast(hex, tokens(theme)['--color-surface']!), hex).toBeGreaterThanOrEqual(3)
  })

  it('give the charts their colours', () => {
    for (const theme of ['light', 'dark'] as const) {
      setDark(theme === 'dark')
      const c = tokens(theme)
      expect(chartColors.value).toMatchObject({ text: c['--color-muted'], grid: c['--color-line'], strong: c['--color-accent'] })
    }
    setDark(false)
  })

  it('writes on a picked colour in black or white, whichever reads', () => {
    expect([textOn('#FFFFFF'), textOn('#FACC15'), textOn('#1B4332'), textOn('#2563EB')]).toEqual(['#000000', '#000000', '#ffffff', '#ffffff'])
    for (const hex of [...PALETTE, '#FFFFFF', '#FFFF00', '#000000', '#777777']) expect(contrast(textOn(hex), hex), hex).toBeGreaterThanOrEqual(4.5)
  })
})

describe('deriveUserTheme and applyUserTheme', () => {
  afterEach(() => {
    applyUserTheme(null, false)
  })

  it('guarantees WCAG AA contrast across all 20 palette colors', () => {
    for (const hex of PALETTE) {
      const theme = deriveUserTheme(hex)
      expect(theme).not.toBeNull()
      expect(contrast(theme!['--color-brand'], '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
      expect(contrast(theme!['--color-accent'], '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
      expect(contrast(theme!['--color-accent'], theme!['--color-tint'])).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('stays readable on the dark theme with all 20 palette colors', () => {
    const c = tokens('dark')
    for (const hex of PALETTE) {
      const theme = deriveUserTheme(hex, true)!
      for (const text of ['ink', 'muted', 'ok', 'warn', 'alert']) {
        expect(contrast(c[`--color-${text}`]!, theme['--color-surface']), `${text} with ${hex}`).toBeGreaterThanOrEqual(4.5)
      }
      for (const other of PALETTE) expect(contrast(other, theme['--color-surface']), `${other} with ${hex}`).toBeGreaterThanOrEqual(3)
      for (const background of [theme['--color-surface'], theme['--color-tint'], theme['--color-canvas']]) {
        expect(contrast(theme['--color-brand'], background), `${hex} on ${background}`).toBeGreaterThanOrEqual(7)
        expect(contrast(theme['--color-accent'], background), `${hex} on ${background}`).toBeGreaterThanOrEqual(4.5)
      }
      expect(contrast(tokens('dark')['--color-on-fill']!, theme['--color-brand'])).toBeGreaterThanOrEqual(4.5)
      expect(contrast('#FFFFFF', theme['--color-strong'])).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('keeps the window of the logo visible in any colour', () => {
    for (const hex of [...PALETTE, '#FFFFFF', '#FFFF00', '#000000']) {
      for (const dark of [false, true]) {
        const theme = deriveUserTheme(hex, dark)!
        for (const beside of [WINDOW, theme['--color-surface']]) {
          expect(contrast(theme['--color-mark'], beside), `${hex} beside ${beside}`).toBeGreaterThanOrEqual(3)
        }
      }
    }
  })

  it('derives the user colour again when the theme is switched', () => {
    applyUserTheme('#2563EB', true)
    const light = document.documentElement.style.getPropertyValue('--color-brand')
    setDark(true)
    expect(document.documentElement.style.getPropertyValue('--color-brand')).toBe(deriveUserTheme('#2563EB', true)!['--color-brand'])
    setDark(false)
    expect(document.documentElement.style.getPropertyValue('--color-brand')).toBe(light)
  })

  it('applies custom properties for non-default colors and clears when disabled', () => {
    applyUserTheme('#2563EB', true)
    for (const key of USER_THEME_CSS_VARS) {
      expect(document.documentElement.style.getPropertyValue(key)).toMatch(/^#[0-9a-f]{6}$/)
    }

    applyUserTheme('#CA8A04', true)
    expect(document.documentElement.style.getPropertyValue('--color-brand')).not.toBe('')

    applyUserTheme('#CA8A04', false)
    for (const key of USER_THEME_CSS_VARS) {
      expect(document.documentElement.style.getPropertyValue(key)).toBe('')
    }
  })
})
