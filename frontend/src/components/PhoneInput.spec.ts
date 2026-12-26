import { describe, expect, it } from 'vitest'

import PhoneInput from '@/components/PhoneInput.vue'
import { mountApp } from '@/test/mount'

async function field(modelValue = '', required = false) {
  const wrapper = await mountApp(PhoneInput, { props: { modelValue, required } })
  const input = wrapper.get('input')
  return {
    input,
    element: input.element,
    /** What the form gets, `undefined` when nothing changed. */
    sent: () => wrapper.emitted<[string]>('update:modelValue')?.at(-1)?.[0],
    set: (value: string) => wrapper.setProps({ modelValue: value }),
  }
}

describe('a phone number', () => {
  it('starts with +48, which alone is no number', async () => {
    const { input, element, sent } = await field()
    expect(element.value).toBe('+48 ')
    expect(element.validationMessage).toBe('')
    await input.setValue('+48 600 100 200')
    expect(sent()).toBe('+48600100200')
    await input.setValue('+48 ')
    expect(sent()).toBe('')
  })

  it.each([
    ['600 100 200', '+48600100200'],
    ['48600100200', '+48600100200'],
    ['+48 +48 600 100 200', '+48600100200'],
    ['+48 +48 +48 600 100 200', '+48600100200'],
    ['+48 000 000 001', '+48000000001'], // as in the demo
    ['+48 \u202a+48 600\u2013100\u2013200\u202c', '+48600100200'],
    ['+48 0049 151 23456789', '+4915123456789'],
    ['+49 (151) 234-567-89', '+4915123456789'],
  ])('takes %s as %s and shows it so', async (typed, number) => {
    const { input, element, sent } = await field()
    await input.setValue(typed)
    expect(sent()).toBe(number)
    expect(element.validationMessage).toBe('')
    await input.trigger('change')
    expect(element.value).toBe(number)
  })

  it('says at the field what is wrong', async () => {
    const { input, element } = await field()
    for (const wrong of ['+48 600', '+48 600 100', '+48 600 100 2000', '600 100', 'abc']) {
      await input.setValue(wrong)
      expect(element.validationMessage, wrong).toContain('z kierunkowym')
    }
    await input.setValue('+48 600100200')
    expect(element.validationMessage).toBe('')
    expect((await field('', true)).element.validationMessage).toContain('z kierunkowym')
  })

  it('can be cleared for a foreign number, the prefix comes back only on leaving', async () => {
    const { input, element } = await field('+48600100200')
    expect(element.value).toBe('+48600100200')
    element.value = '' // setValue() would also leave the field
    await input.trigger('input')
    expect(element.value).toBe('')
    await input.trigger('change')
    expect(element.value).toBe('+48 ')
  })

  it('follows a number set by the form', async () => {
    const { element, set } = await field()
    await set('+48600100200')
    expect(element.value).toBe('+48600100200')
    await set('')
    expect(element.value).toBe('+48 ')
  })
})
