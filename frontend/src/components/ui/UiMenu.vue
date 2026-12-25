<script setup lang="ts">
/**
 * A list of actions in a dropdown; the trigger comes from the `trigger` slot ({ toggle, open }).
 * Plain buttons in a list (Tab moves between them), not an ARIA menu with arrow keys. What stands
 * above the list, behind a line: the `before` slot ({ close }).
 */
import { Check, type LucideIcon } from '@lucide/vue'

import UiDropdown from '@/components/ui/UiDropdown.vue'

export interface MenuItem {
  label: string
  command: () => void
  icon?: LucideIcon
  /** The one in use, in a menu that picks one of several. */
  current?: boolean
}

defineProps<{ items: MenuItem[]; align?: 'left' | 'right'; up?: boolean; sheet?: boolean }>()
</script>

<template>
  <UiDropdown :align="align ?? 'right'" :up="up" :sheet="sheet">
    <template #trigger="{ toggle, open }">
      <slot name="trigger" :toggle="toggle" :open="open" />
    </template>
    <template #default="{ close }">
      <template v-if="$slots.before">
        <slot name="before" :close="close" />
        <hr class="mx-2 my-1 border-line" aria-hidden="true">
      </template>
      <ul class="flex flex-col">
        <li v-for="item in items" :key="item.label">
          <button
            type="button"
            class="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm whitespace-nowrap hover:bg-tint hover:text-brand focus-visible:bg-tint focus-visible:outline-none"
            :aria-current="item.current || undefined"
            @click="close(); item.command()"
          >
            <component :is="item.icon" v-if="item.icon" class="size-5 shrink-0 text-muted" aria-hidden="true" />
            {{ item.label }}
            <Check v-if="item.current" class="ml-auto size-4 shrink-0 text-accent" aria-hidden="true" />
          </button>
        </li>
      </ul>
    </template>
  </UiDropdown>
</template>
