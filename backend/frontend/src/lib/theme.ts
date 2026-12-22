/** Derive accessible Light-Mode CSS theme tokens from a user's chosen palette color. */

export const USER_THEME_CSS_VARS = [
  '--color-forest',
  '--color-sage',
  '--color-leaf',
  '--color-canvas',
  '--color-line',
] as const

interface Rgb {
  r: number
  g: number
  b: number
}

const WHITE: Rgb = { r: 255, g: 255, b: 255 }
const DARK_NEUTRAL: Rgb = { r: 17, g: 17, b: 17 }
const BORDER_BASE: Rgb = { r: 226, g: 232, b: 229 }
const DEFAULT_FOREST_HEX = '#1B4332'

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
  leaf?: Rgb,
): Rgb {
  let lo = minWeight
  let hi = 0.9
  const meets = (c: Rgb) => {
    const quantized = roundRgb(c)
    return (
      contrastRatio(quantized, WHITE) >= minContrastVsWhite &&
      (!leaf || contrastRatio(quantized, leaf) >= 4.65)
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

export interface DerivedUserTheme {
  '--color-forest': string
  '--color-sage': string
  '--color-leaf': string
  '--color-canvas': string
  '--color-line': string
}

/** Derive cohesive Light-Mode UI tokens from `colorHex`, returning `null` for invalid hexes. */
export function deriveUserTheme(colorHex: string): DerivedUserTheme | null {
  const base = parseHex(colorHex)
  if (!base) return null

  const canvas = roundRgb(mixRgb(WHITE, base, 0.035))
  const leaf = roundRgb(mixRgb(WHITE, base, 0.1))
  const line = roundRgb(mixRgb(BORDER_BASE, base, 0.14))

  const baseLum = relativeLuminance(base)
  let forest: Rgb
  let sage: Rgb

  if (baseLum < 0.07) {
    forest = mixRgb(base, DARK_NEUTRAL, 0.04)
    const lifted = roundRgb(mixRgb(base, WHITE, 0.14))
    sage =
      contrastRatio(lifted, WHITE) >= 4.8 && contrastRatio(lifted, leaf) >= 4.65
        ? lifted
        : darkenToContrast(base, 0.0, 4.8, leaf)
  } else {
    forest = darkenToContrast(base, 0.28, 6.2, leaf)
    sage = darkenToContrast(base, 0.08, 4.8, leaf)
  }

  return {
    '--color-forest': toHex(forest),
    '--color-sage': toHex(sage),
    '--color-leaf': toHex(leaf),
    '--color-canvas': toHex(canvas),
    '--color-line': toHex(line),
  }
}

/** Apply the user-derived theme to `:root`, or clear overrides back to Biophilic Forest defaults. */
export function applyUserTheme(colorHex: string | null | undefined, enabled: boolean): void {
  const root = document.documentElement
  if (!enabled || !colorHex || colorHex.toUpperCase() === DEFAULT_FOREST_HEX) {
    for (const key of USER_THEME_CSS_VARS) {
      root.style.removeProperty(key)
    }
    return
  }
  const tokens = deriveUserTheme(colorHex)
  if (!tokens) return
  for (const key of USER_THEME_CSS_VARS) {
    root.style.setProperty(key, tokens[key])
  }
}
