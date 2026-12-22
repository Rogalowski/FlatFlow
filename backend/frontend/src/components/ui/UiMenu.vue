<script setup lang="ts">
/**
 * A list of actions in a dropdown; the trigger comes from the `trigger` slot ({ toggle, open }).
 * Plain buttons in a list (Tab moves between them), not an ARIA menu with arrow keys.
 */
import UiDropdown from '@/components/ui/UiDropdown.vue'

export interface MenuItem {
  label: string
  command: () => void
}

defineProps<{ items: MenuItem[]; align?: 'left' | 'right'; up?: boolean }>()
</script>

<template>
  <UiDropdown :align="align ?? 'right'" :up="up">
    <template #trigger="{ toggle, open }">
      <slot name="trigger" :toggle="toggle" :open="open" />
    </template>
    <template #default="{ close }">
      <ul class="flex flex-col">
        <li v-for="item in items" :key="item.label">
          <button
            type="button"
            class="w-full rounded-lg px-3 py-2 text-left text-sm whitespace-nowrap hover:bg-leaf hover:text-forest focus-visible:bg-leaf focus-visible:outline-none"
            @click="close(); item.command()"
          >
            {{ item.label }}
          </button>
        </li>
      </ul>
    </template>
  </UiDropdown>
</template>
