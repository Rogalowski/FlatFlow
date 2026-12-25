/** The light or dark theme of this device, and accessible CSS tokens derived from the palette colour a
 *  user picked. */

import { ref } from 'vue'

export const USER_THEME_CSS_VARS = [
  '--color-brand',
  '--color-accent',
  '--color-tint',
  '--color-canvas',
  '--color-surface',
  '--color-line',
  '--color-strong',
  '--color-mark',
] as const

interface Rgb {
  r: number
  g: number
  b: number
}

const WHITE: Rgb = { r: 255, g: 255, b: 255 }
const DARK_NEUTRAL: Rgb = { r: 17, g: 17, b: 17 }
const BORDER_BASE: Rgb = { r: 230, g: 228, b: 229 }
// As light as the canvas, the surface and the lines of the dark theme in main.css, but grey: mixed with
// the user's colour they all take its hue, not the aubergine next to it
const DARK_CANVAS: Rgb = { r: 14, g: 13, b: 15 }
const DARK_SURFACE: Rgb = { r: 22, g: 20, b: 22 }
const DARK_LINE: Rgb = { r: 52, g: 50, b: 53 }
const WINDOW: Rgb = { r: 255, g: 215, b: 94 } // the yellow of BrandMark.vue

const STORAGE_KEY = 'mieszkownik.theme' // also read by the script in backend/config/templates/index.html

function parseHex(hex: string): Rgb | null {
  const cleaned = hex.trim().replace(/^#/, '')
  if (!/^[0-9a-fA-F]{6}$/.test(cleaned)) return null
  return {
    r: Number.parseInt(cleaned.slice(0, 2), 16),
    g: Number.parseInt(cleaned.slice(2, 4), 16),
    b: Number.parseInt(cleaned.slice(4, 6), 16),
  }
}

function roundRgb({ r, g, b }: Rgb): Rgb {
  const clamp = (n: number) => Math.max(0, Math.min(255, Math.round(n)))
  return { r: clamp(r), g: clamp(g), b: clamp(b) }
}

function toHex(rgb: Rgb): string {
  const { r, g, b } = roundRgb(rgb)
  const byte = (n: number) => n.toString(16).padStart(2, '0')
  return `#${byte(r)}${byte(g)}${byte(b)}`
}

function mixRgb(a: Rgb, b: Rgb, weightB: number): Rgb {
  const t = Math.max(0, Math.min(1, weightB))
  return {
    r: a.r + (b.r - a.r) * t,
    g: a.g + (b.g - a.g) * t,
    b: a.b + (b.b - a.b) * t,
  }
}

function srgbToLinear(channel: number): number {
  const s = channel / 255
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
}

function relativeLuminance({ r, g, b }: Rgb): number {
  return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b)
}

function contrastRatio(a: Rgb, b: Rgb): number {
  const l1 = relativeLuminance(a)
  const l2 = relativeLuminance(b)
  const lighter = Math.max(l1, l2)
  const darker = Math.min(l1, l2)
  return (lighter + 0.05) / (darker + 0.05)
}

function darkenToContrast(
  base: Rgb,
  minWeight: number,
  minContrastVsWhite: number,
  tint?: Rgb,
): Rgb {
  let lo = minWeight
  let hi = 0.9
  const meets = (c: Rgb) => {
    const quantized = roundRgb(c)
    return (
      contrastRatio(quantized, WHITE) >= minContrastVsWhite &&
      (!tint || contrastRatio(quantized, tint) >= 4.65)
    )
  }
  const start = mixRgb(base, DARK_NEUTRAL, lo)
  if (meets(start)) return start
  for (let i = 0; i < 18; i += 1) {
    const mid = (lo + hi) / 2
    if (meets(mixRgb(base, DARK_NEUTRAL, mid))) hi = mid
    else lo = mid
  }
  return mixRgb(base, DARK_NEUTRAL, hi)
}

/** The colour, mixed with white or a dark one until it stands out from every one of the others. */
function shiftToContrast(base: Rgb, toward: Rgb, minimum: number, others: Rgb[]): Rgb {
  let weight = 0
  let color = roundRgb(base)
  while (weight < 1 && others.some((b) => contrastRatio(color, b) < minimum)) {
    weight += 0.02
    color = roundRgb(mixRgb(base, toward, weight))
  }
  return color
}

/** Black or white, whichever reads better on a colour picked by a user (4.5:1 on any). */
export function textOn(colorHex: string): '#000000' | '#ffffff' {
  const base = parseHex(colorHex) ?? WHITE
  return contrastRatio(base, WHITE) >= contrastRatio(base, { r: 0, g: 0, b: 0 }) ? '#ffffff' : '#000000'
}

export type DerivedUserTheme = Record<(typeof USER_THEME_CSS_VARS)[number], string>

/** Derive cohesive UI tokens from `colorHex` for the light or the dark theme, returning `null` for
 *  invalid hexes. */
export function deriveUserTheme(colorHex: string, dark = false): DerivedUserTheme | null {
  const base = parseHex(colorHex)
  if (!base) return null
  if (dark) {
    const surface = roundRgb(mixRgb(DARK_SURFACE, base, 0.06))
    const tint = roundRgb(mixRgb(DARK_SURFACE, base, 0.22))
    return {
      '--color-brand': toHex(shiftToContrast(base, WHITE, 9, [surface, tint])),
      '--color-accent': toHex(shiftToContrast(base, WHITE, 5.5, [surface, tint])),
      '--color-tint': toHex(tint),
      '--color-canvas': toHex(mixRgb(DARK_CANVAS, base, 0.04)),
      '--color-surface': toHex(surface),
      '--color-line': toHex(mixRgb(DARK_LINE, base, 0.14)),
      '--color-strong': toHex(darkenToContrast(base, 0.28, 9)), // as deep as the tiles beside it
      '--color-mark': toHex(shiftToContrast(shiftToContrast(base, WHITE, 3, [surface]), DARK_NEUTRAL, 3, [WINDOW])),
    }
  }

  const canvas = roundRgb(mixRgb(WHITE, base, 0.035))
  const tint = roundRgb(mixRgb(WHITE, base, 0.1))
  const line = roundRgb(mixRgb(BORDER_BASE, base, 0.14))

  const brand = darkenToContrast(base, 0.28, 6.2, tint)
  const accent = darkenToContrast(base, 0.08, 4.8, tint)

  return {
    '--color-brand': toHex(brand),
    '--color-accent': toHex(accent),
    '--color-tint': toHex(tint),
    '--color-canvas': toHex(canvas),
    '--color-surface': toHex(WHITE),
    '--color-line': toHex(line),
    '--color-strong': toHex(brand),
    '--color-mark': toHex(brand),
  }
}

/** Whether this device uses the dark theme. The page starts with it: `index.html` sets the attribute
 *  before the first paint. */
export const isDark = ref(document.documentElement.dataset.theme === 'dark')
let own: { color: string | null | undefined; enabled: boolean } = { color: null, enabled: false }

export function setDark(dark: boolean): void {
  isDark.value = dark
  if (dark) document.documentElement.dataset.theme = 'dark'
  else delete document.documentElement.dataset.theme
  try {
    localStorage.setItem(STORAGE_KEY, dark ? 'dark' : 'light')
  } catch {
    // Storage blocked by the browser: the choice lasts until the page is closed
  }
  applyUserTheme(own.color, own.enabled)
}

/** Apply the user-derived theme to `:root`, or clear the overrides back to the colours of the app. */
export function applyUserTheme(colorHex: string | null | undefined, enabled: boolean): void {
  own = { color: colorHex, enabled }
  const root = document.documentElement
  const custom = enabled && colorHex
  const tokens = custom ? deriveUserTheme(colorHex, isDark.value) : null
  if (custom && !tokens) return
  for (const key of USER_THEME_CSS_VARS) {
    if (tokens) root.style.setProperty(key, tokens[key])
    else root.style.removeProperty(key)
  }
}
