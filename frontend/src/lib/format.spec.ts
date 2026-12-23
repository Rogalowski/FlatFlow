import { describe, expect, it } from 'vitest'

import { addDays, addMonths, weekOf } from './dates'
import { day, money, percent, quantity, rate, unitLabel } from './format'

/** Intl separates with no-break spaces; compare with plain ones. */
function plain(text: string): string {
  return text.replace(/\u00a0|\u202f/g, ' ')
}

describe('money', () => {
  it('formats the decimal string exactly, in both languages', () => {
    expect(plain(money('12345.5', 'pl'))).toBe('12 345,50 zł')
    expect(plain(money('1234.5', 'pl'))).toBe('1234,50 zł') // Polish groups from 5 digits
    expect(plain(money('1234.5', 'en'))).toBe('PLN 1,234.50')
    // Beyond float precision: a string keeps every digit
    expect(plain(money('12345678901234567.89', 'en'))).toBe('PLN 12,345,678,901,234,567.89')
  })

  it('shows a dash for a missing amount', () => {
    expect(money(null, 'pl')).toBe('\u2014')
  })
})

describe('other numbers and dates', () => {
  it('formats quantities, percentages, unit prices and days', () => {
    expect(quantity('10.500', 'pl')).toBe('10,5')
    expect(percent('0.2971', 'en')).toBe('29.71%')
    expect(plain(rate('0.056820', 'pl'))).toBe('0,05682 zł')
    expect(plain(rate('15.490000', 'en'))).toBe('PLN 15.49')
    expect(day('2026-03-02')).toBe('02.03.2026')
    expect([unitLabel('m3'), unitLabel('m2'), unitLabel('kWh'), unitLabel('')]).toEqual(['m³', 'm²', 'kWh', ''])
  })

  it('finds the first day of a week and moves by days and months', () => {
    expect(weekOf('2026-12-20', 0)).toBe('2026-12-14') // a Sunday
    expect(weekOf('2026-12-14', 0)).toBe('2026-12-14')
    expect(weekOf('2026-12-14', 5)).toBe('2026-12-12') // weeks from Saturday
    expect(weekOf('2026-12-13', 6)).toBe('2026-12-13')
    expect(addDays('2026-02-27', 2)).toBe('2026-03-01')
    expect(addMonths('2026-12-19', 1)).toBe('2027-01-01')
  })
})
