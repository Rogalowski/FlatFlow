import { describe, expect, it } from 'vitest'

import { compare, normalize, progress, sameDecimal, shift, sum } from './decimal'

describe('decimal strings', () => {
  it('compare equal values written differently', () => {
    expect(normalize('03268.500')).toBe('3268.5')
    expect(normalize('-0.00')).toBe('0')
    expect(sameDecimal('3268', '3268.000')).toBe(true)
    expect(sameDecimal('466,7', '466.70')).toBe(true)
    expect(sameDecimal('466.7', '466.71')).toBe(false)
  })

  it('order values', () => {
    expect(compare('150.00', '120')).toBe(1)
    expect(compare('99.9', '100')).toBe(-1)
    expect(compare('-5', '-12.5')).toBe(1)
    expect(compare('-1', '0')).toBe(-1)
    expect(compare('10.10', '10.1')).toBe(0)
  })

  it('move the decimal point without a float', () => {
    expect(shift('23', -2)).toBe('0.23')
    expect(shift('8', -2)).toBe('0.08')
    expect(shift('5.5', -2)).toBe('0.055')
    expect(shift('0.2300', 2)).toBe('23')
    expect(shift('0.0825', 2)).toBe('8.25')
    expect(shift('0', 2)).toBe('0')
  })

  it('give the paid part of a bar between 0 and 1', () => {
    expect(progress('200.00', '459.89')).toBeCloseTo(0.4349, 3)
    expect(progress('500', '459.89')).toBe(1)
    expect(progress('0', '0.00')).toBe(1)
  })

  it('add exactly on a fixed scale', () => {
    expect(sum(['0.4418', '0.2971', '0.2611'], 4)).toBe('1.0000')
    expect(sum(['0.1', '0.2'])).toBe('0.30')
    expect(sum(['-5.50', '2'])).toBe('-3.50')
    expect(sum([])).toBe('0.00')
  })
})
