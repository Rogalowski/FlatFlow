<script setup lang="ts">
/**
 * Who the apartment is for and which modules it uses (stage 13): the same fields in the dialog of
 * a new apartment and in the settings. Every kind is a room of the flat, like the sections.
 */
import { useI18n } from 'vue-i18n'

import SectionIcon from '@/components/SectionIcon.vue'
import { MODULES } from '@/navigation'
import { room, type Room } from '@/lib/rooms'
import type { Kind, Module } from '@/stores/session'

const KINDS: { value: Kind; photo: Room }[] = [
  { value: 'FAMILY', photo: 'kitchen' },
  { value: 'SHARED', photo: 'armchair' },
  { value: 'RENTAL', photo: 'hall' },
]

const kind = defineModel<Kind>('kind', { required: true })
const modules = defineModel<Module[]>('modules', { required: true })
const { t } = useI18n()
</script>

<template>
  <fieldset class="flex flex-col gap-2">
    <legend class="mb-2 text-sm font-medium">
      {{ t('kinds.label') }}
    </legend>
    <label
      v-for="k in KINDS"
      :key="k.value"
      class="flex cursor-pointer items-center gap-3 overflow-hidden rounded-xl border-2 pr-4 transition-colors has-focus-visible:ring-2 has-focus-visible:ring-accent"
      :class="kind === k.value ? 'border-brand bg-tint' : 'border-line hover:border-accent'"
    >
      <img :src="room(k.photo)" alt="" width="960" height="420" class="quarter-br h-20 w-20 shrink-0 self-stretch object-cover">
      <span class="min-w-0 flex-1 py-2.5">
        <span class="block font-semibold text-brand">{{ t(`kinds.${k.value}`) }}</span>
        <span class="block text-sm text-muted">{{ t(`kinds.hint.${k.value}`) }}</span>
      </span>
      <input v-model="kind" type="radio" name="kind" :value="k.value" class="check shrink-0">
    </label>
  </fieldset>

  <fieldset class="flex flex-col gap-2">
    <legend class="mb-2 text-sm font-medium">
      {{ t('modules.label') }}
    </legend>
    <div class="flex flex-wrap gap-2">
      <label
        v-for="m in MODULES"
        :key="m.value"
        class="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm"
        :class="modules.includes(m.value) ? 'border-accent bg-tint text-brand' : 'border-line text-muted'"
      >
        <input v-model="modules" type="checkbox" class="check" :value="m.value">
        <SectionIcon :icon="m.icon" :tone="m.tone" />
        {{ t(`modules.${m.value}`) }}
      </label>
    </div>
    <p class="text-xs" :class="modules.length ? 'text-muted' : 'text-alert'" aria-live="polite">
      {{ modules.length ? t('modules.hint') : t('modules.pickOne') }}
    </p>
  </fieldset>
</template>
