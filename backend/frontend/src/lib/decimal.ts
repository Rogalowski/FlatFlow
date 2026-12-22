/** Comparing decimal strings without turning them into floats (`"3268.000"` equals `"3268"`). */

export function normalize(value: string): string {
  const text = value.trim().replace(',', '.')
  const negative = text.startsWith('-')
  const [whole = '0', fraction = ''] = text.replace(/^[-+]/, '').split('.')
  const int = whole.replace(/^0+(?=\d)/, '') || '0'
  const frac = fraction.replace(/0+$/, '')
  const body = frac ? `${int}.${frac}` : int
  return negative && body !== '0' ? `-${body}` : body
}

export function sameDecimal(a: string, b: string): boolean {
  return normalize(a) === normalize(b)
}

/** Order of two decimal strings (-1, 0, 1), digit by digit. */
export function compare(a: string, b: string): number {
  const x = normalize(a)
  const y = normalize(b)
  const negative = x.startsWith('-')
  if (negative !== y.startsWith('-')) return negative ? -1 : 1
  const [xi = '0', xf = ''] = x.replace('-', '').split('.')
  const [yi = '0', yf = ''] = y.replace('-', '').split('.')
  const width = Math.max(xf.length, yf.length)
  const left = xi.padStart(yi.length, '0') + xf.padEnd(width, '0')
  const right = yi.padStart(xi.length, '0') + yf.padEnd(width, '0')
  const order = left < right ? -1 : left > right ? 1 : 0
  return negative ? -order : order
}

/** Moves the decimal point: `shift("23", -2)` is `"0.23"` (VAT in percent ↔ fraction). */
export function shift(value: string, places: number): string {
  const text = normalize(value)
  const negative = text.startsWith('-')
  const [int = '0', frac = ''] = text.replace('-', '').split('.')
  let digits = int + frac
  let point = int.length + places
  if (point <= 0) {
    digits = '0'.repeat(1 - point) + digits
    point = 1
  }
  if (point > digits.length) digits += '0'.repeat(point - digits.length)
  const result = normalize(`${digits.slice(0, point)}.${digits.slice(point)}`)
  return negative && result !== '0' ? `-${result}` : result
}

/** `paid / total` as a share of a bar (0..1), display only: the amounts stay strings. */
export function progress(paid: string, total: string): number {
  const whole = Number(total)
  return whole > 0 ? Math.min(1, Math.max(0, Number(paid) / whole)) : 1
}

function units(value: string, scale: number): bigint {
  const text = normalize(value)
  const [int = '0', frac = ''] = text.replace('-', '').split('.')
  const whole = BigInt(int + frac.padEnd(scale, '0').slice(0, scale))
  return text.startsWith('-') ? -whole : whole
}

/** Exact sum on `scale` decimals (BigInt), e.g. the room weights `"1.0000"`. */
export function sum(values: readonly string[], scale = 2): string {
  const total = values.reduce((acc, value) => acc + units(value, scale), 0n)
  const digits = (total < 0n ? -total : total).toString().padStart(scale + 1, '0')
  const text = scale ? `${digits.slice(0, -scale)}.${digits.slice(-scale)}` : digits
  return total < 0n ? `-${text}` : text
}
