<script setup lang="ts">
/** A kind of waste: a small bin in the colour of the sorting system and the name (the colour alone
 *  says nothing to a screen reader or to the colour-blind). */
import { useI18n } from 'vue-i18n'

import { FRACTIONS, type Fraction } from '@/lib/waste'

defineProps<{ fraction: Fraction; label?: string }>()
const { t } = useI18n()
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-1.5">
    <!-- The white edge shows only on a dark card, where the dark bins would sink -->
    <svg viewBox="0 0 16 18" class="h-4.5 w-4 shrink-0" stroke="#fff" stroke-opacity=".6" stroke-width=".75" aria-hidden="true">
      <rect x="1" y="1.5" width="14" height="3" rx="1.25" :fill="FRACTIONS[fraction]" />
      <path d="M2.25 5.5h11.5l-1.1 10a1.5 1.5 0 0 1-1.5 1.3H4.85a1.5 1.5 0 0 1-1.5-1.3Z" :fill="FRACTIONS[fraction]" />
    </svg>
    <span class="min-w-0 break-words">{{ label || t(`waste.fraction.${fraction}`) }}</span>
  </span>
</template>
