import { describe, expect, it } from 'vitest'

import en from './en.json'
import pl from './pl.json'

function keys(messages: object, prefix = ''): string[] {
  return Object.entries(messages).flatMap(([key, value]) =>
    typeof value === 'object' && value !== null ? keys(value, `${prefix}${key}.`) : [`${prefix}${key}`],
  )
}

describe('translations', () => {
  it('have the same keys in Polish and English', () => {
    expect(keys(en).sort()).toEqual(keys(pl).sort())
  })

  // Literal keys only: keys built in a template (status.${s}) are covered by the values tests
  it('have every key the code asks for by name', () => {
    const known = new Set(keys(pl))
    const files = import.meta.glob('/src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true })
    const used = Object.entries(files)
      .filter(([file]) => !file.endsWith('.spec.ts'))
      .flatMap(([file, source]) =>
        [...(source as string).matchAll(/\b(?:t|te)\(\s*'([a-zA-Z]+(?:\.[a-zA-Z_]+)+)'/g)].map((m) => `${file}: ${m[1]}`),
      )
    expect(used.length).toBeGreaterThan(100)
    expect(used.filter((entry) => !known.has(entry.split(': ')[1]!))).toEqual([])
  })

  it('have no empty texts', () => {
    const empty = [pl, en].flatMap((messages) =>
      keys(messages).filter((key) => {
        const value = key.split('.').reduce<unknown>((node, part) => (node as Record<string, unknown>)[part], messages)
        return typeof value !== 'string' || !value.trim()
      }),
    )
    expect(empty).toEqual([])
  })
})

describe('counted texts', () => {
  it('use the singular only for one', async () => {
    const { i18n } = await import('./index')
    const { t, locale } = i18n.global
    locale.value = 'pl'
    expect([1, 2, 5, 0].map((n) => t('maintenance.daysLeft', n))).toEqual([
      '1 dzień do terminu',
      '2 dni do terminu',
      '5 dni do terminu',
      '0 dni do terminu',
    ])
    locale.value = 'en'
    expect([1, 3].map((n) => t('maintenance.every', n))).toEqual(['every day', 'every 3 days'])
    locale.value = 'pl'
  })
})
