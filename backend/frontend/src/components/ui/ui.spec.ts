import { describe, expect, it, vi } from 'vitest'
import { beforeEach } from 'vitest'
import { defineComponent, h, ref } from 'vue'

import OverlayHost from '@/components/OverlayHost.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import UiMenu from '@/components/ui/UiMenu.vue'
import UiNumber from '@/components/ui/UiNumber.vue'
import UiSelect from '@/components/ui/UiSelect.vue'
import { useConfirm } from '@/lib/confirm'
import { useFeedback } from '@/lib/feedback'
import { freshPinia, mountApp, settle } from '@/test/mount'

// Teleported toasts of an earlier test must not be found by the next one
beforeEach(() => {
  document.body.innerHTML = ''
})

describe('the dialog', () => {
  it('has its content only while open, and Esc or the close button closes it', async () => {
    const wrapper = await mountApp(UiDialog, {
      props: { visible: false, header: 'Nagłówek', 'onUpdate:visible': (v: boolean) => wrapper.setProps({ visible: v }) },
      slots: { default: '<p>Treść</p>' },
    })
    const dialog = wrapper.find('dialog').element as HTMLDialogElement
    expect(wrapper.text()).not.toContain('Treść')

    await wrapper.setProps({ visible: true })
    await settle()
    expect(dialog.open).toBe(true)
    expect(wrapper.text()).toContain('Nagłówek')
    expect(wrapper.text()).toContain('Treść')

    await wrapper.find('dialog').trigger('cancel') // the browser's Esc
    await settle()
    expect(dialog.open).toBe(false)
    expect(wrapper.text()).not.toContain('Treść')

    await wrapper.setProps({ visible: true })
    await settle()
    await wrapper.find('header button').trigger('click')
    await settle()
    expect(wrapper.props('visible')).toBe(false)
  })
})

describe('the confirmation and the toasts', () => {
  it('run the action only after "yes" and show what happened', async () => {
    const pinia = freshPinia()
    const accept = vi.fn()
    const Asker = defineComponent({
      setup() {
        const confirm = useConfirm()
        const feedback = useFeedback()
        return () =>
          h('div', [
            h('button', { id: 'ask', onClick: () => confirm.require({ message: 'Usunąć pokój?', accept }) }),
            h('button', { id: 'fail', onClick: () => feedback.fail('Nie udało się') }),
            h(OverlayHost),
          ])
      },
    })
    const wrapper = await mountApp(Asker, { attachTo: document.body }, pinia)
    await wrapper.find('#ask').trigger('click')
    await settle()
    expect(wrapper.text()).toContain('Usunąć pokój?')
    const no = wrapper.findAll('button').find((b) => b.text() === 'Nie')!
    await no.trigger('click')
    await settle()
    expect(accept).not.toHaveBeenCalled()
    expect(wrapper.text()).not.toContain('Usunąć pokój?')

    await wrapper.find('#ask').trigger('click')
    await settle()
    await wrapper.findAll('button').find((b) => b.text() === 'Tak')!.trigger('click')
    expect(accept).toHaveBeenCalledTimes(1)

    await wrapper.find('#fail').trigger('click')
    await settle()
    // The toasts are teleported (to the body or the topmost dialog), outside the wrapper
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('Nie udało się')
    wrapper.unmount()
  })
})

describe('the fields', () => {
  it('give a whole number or null, and keep the type of the chosen value', async () => {
    const number = ref<number | null>(5)
    const choice = ref<number | null>(null)
    const Fields = defineComponent({
      setup: () => () =>
        h('div', [
          h(UiNumber, { modelValue: number.value, 'onUpdate:modelValue': (v: number | null) => (number.value = v) }),
          h(UiSelect<number>, {
            modelValue: choice.value,
            'onUpdate:modelValue': (v: number | null) => (choice.value = v),
            options: [
              { value: 1, label: 'Gaz' },
              { value: 2, label: 'Prąd' },
            ],
            placeholder: 'Wybierz',
          }),
        ]),
    })
    const wrapper = await mountApp(Fields)
    const input = wrapper.find('input')
    await input.setValue('12')
    expect(number.value).toBe(12)
    await input.setValue('')
    expect(number.value).toBeNull()
    await wrapper.find('select').setValue('2')
    expect(choice.value).toBe(2)
    expect(wrapper.findAll('option').map((o) => o.text())).toEqual(['Wybierz', 'Gaz', 'Prąd'])
  })
})

describe('the menu', () => {
  it('opens from its trigger, runs a command and closes', async () => {
    const command = vi.fn()
    const wrapper = await mountApp(UiMenu, {
      props: { items: [{ label: 'Archiwizuj', command }] },
      slots: { trigger: '<template #trigger="{ toggle }"><button id="more" @click="toggle">…</button></template>' },
    })
    const item = () => wrapper.findAll('button').find((b) => b.text() === 'Archiwizuj')
    expect(item()).toBeUndefined()
    await wrapper.find('#more').trigger('click')
    await item()!.trigger('click')
    expect(command).toHaveBeenCalledTimes(1)
    expect(item()).toBeUndefined()
  })
})

describe('toasts over a dialog', () => {
  it('move into the open dialog (the page under a modal dialog is inert) and back', async () => {
    const pinia = freshPinia()
    const open = ref(false)
    const Page = defineComponent({
      setup() {
        const feedback = useFeedback()
        return () =>
          h('div', [
            h(UiDialog, { visible: open.value, 'onUpdate:visible': (v: boolean) => (open.value = v), header: 'Okno' }, () => 'Treść'),
            h('button', { id: 'fail', onClick: () => feedback.fail('Błąd zapisu') }),
            h(OverlayHost),
          ])
      },
    })
    const wrapper = await mountApp(Page, { attachTo: document.body }, pinia)
    await wrapper.find('#fail').trigger('click')
    await settle()
    expect(document.querySelector('[role="alert"]')?.closest('dialog')).toBeNull()

    open.value = true
    await settle()
    const alert = document.querySelector('[role="alert"]')
    expect(alert?.textContent).toContain('Błąd zapisu')
    expect(alert?.closest('dialog')?.textContent).toContain('Okno')

    open.value = false
    await settle()
    expect(document.querySelector('[role="alert"]')?.closest('dialog')).toBeNull()
    wrapper.unmount()
  })
})
