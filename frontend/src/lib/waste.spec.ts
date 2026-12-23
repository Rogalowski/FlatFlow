import { describe, expect, it } from 'vitest'

import { BATCH, byMonth, guess, nearKey, repeat } from '@/lib/waste'

describe('the dates of a repeated collection', () => {
  it('goes every N weeks up to the last day, over a change of the clocks and of the year', () => {
    expect(repeat('2026-10-12', 2, '2026-11-23')).toEqual(['2026-10-12', '2026-10-26', '2026-11-09', '2026-11-23'])
    expect(repeat('2026-12-21', 1, '2027-01-10')).toEqual(['2026-12-21', '2026-12-28', '2027-01-04'])
  })

  it('is one day without a repeat, nothing without a day, and never endless', () => {
    expect(repeat('2026-10-12', 0, '')).toEqual(['2026-10-12'])
    expect(repeat('', 2, '2026-12-31')).toEqual([])
    expect(repeat('0002-01-01', 1, '2026-12-31')).toHaveLength(BATCH + 1)
  })
})

it('guesses the kinds from the names municipalities use', () => {
  const names = {
    'Odpady zmieszane': ['MIXED'],
    'Odpady komunalne': ['MIXED'],
    'Metale i tworzywa sztuczne': ['PLASTIC'],
    'Papier, SZKŁO': ['PAPER', 'GLASS'],
    'Odpady komunalne: papier': ['PAPER'],
    Bioodpady: ['BIO'],
    'Odpady BIO i zielone': ['BIO'],
    'Termin odbioru: papier': ['PAPER'],
    'Popiół': ['ASH'],
    Wielkogabaryty: ['BULKY'],
    Choinki: ['OTHER'],
  }
  for (const [name, kinds] of Object.entries(names)) expect(guess(name), name).toEqual(kinds)
})

it('groups the list by months and days', () => {
  const pickups = ['2026-12-24', '2026-12-24', '2026-12-30', '2027-01-07'].map((date, id) => ({ id, date }))
  expect(byMonth(pickups).map((m) => [m.month, m.days.map((d) => [d.date, d.pickups.map((p) => p.id)])])).toEqual([
    ['2026-12', [['2026-12-24', [0, 1]], ['2026-12-30', [2]]]],
    ['2027-01', [['2027-01-07', [3]]]],
  ])
})

it('names today and tomorrow', () => {
  expect(['2026-12-31', '2027-01-01', '2027-01-02'].map((d) => nearKey(d, '2026-12-31'))).toEqual(['waste.today', 'waste.tomorrow', null])
})
