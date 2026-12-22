import { afterEach, describe, expect, it } from 'vitest'

import { USER_THEME_CSS_VARS, applyUserTheme, deriveUserTheme } from './theme'

const PALETTE = [
  '#1B4332',
  '#2563EB',
  '#EA580C',
  '#9333EA',
  '#DC2626',
  '#0891B2',
  '#CA8A04',
  '#DB2777',
  '#64748B',
  '#16A34A',
  '#1E3A8A',
  '#65A30D',
  '#881337',
  '#78350F',
  '#581C87',
  '#0C4A6E',
  '#C026D3',
  '#0F766E',
  '#B45309',
  '#3F6212',
]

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

describe('deriveUserTheme and applyUserTheme', () => {
  afterEach(() => {
    applyUserTheme(null, false)
  })

  it('guarantees WCAG AA contrast across all 20 palette colors', () => {
    for (const hex of PALETTE) {
      const theme = deriveUserTheme(hex)
      expect(theme).not.toBeNull()
      expect(contrast(theme!['--color-forest'], '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
      expect(contrast(theme!['--color-sage'], '#FFFFFF')).toBeGreaterThanOrEqual(4.5)
      expect(contrast(theme!['--color-sage'], theme!['--color-leaf'])).toBeGreaterThanOrEqual(4.5)
    }
  })

  it('applies custom properties for non-default colors and clears when disabled or default forest', () => {
    applyUserTheme('#2563EB', true)
    for (const key of USER_THEME_CSS_VARS) {
      expect(document.documentElement.style.getPropertyValue(key)).toMatch(/^#[0-9a-f]{6}$/)
    }

    applyUserTheme('#1B4332', true)
    for (const key of USER_THEME_CSS_VARS) {
      expect(document.documentElement.style.getPropertyValue(key)).toBe('')
    }

    applyUserTheme('#CA8A04', true)
    expect(document.documentElement.style.getPropertyValue('--color-forest')).not.toBe('')

    applyUserTheme('#CA8A04', false)
    for (const key of USER_THEME_CSS_VARS) {
      expect(document.documentElement.style.getPropertyValue(key)).toBe('')
    }
  })
})
