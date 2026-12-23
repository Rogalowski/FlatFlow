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
      <path d="M4 14h2.5v3.5H4zM9.5 14H12v3.5H9.5z" class="fill-ink" />
      <path d="M2.25 5.5h11.5l-.9 9.3a1.5 1.5 0 0 1-1.5 1.35h-6.7a1.5 1.5 0 0 1-1.5-1.35z" :fill="FRACTIONS[fraction]" />
      <path d="M1 5.5V4.25A1.75 1.75 0 0 1 2.75 2.5H6a1 1 0 0 1 1-1.5h2a1 1 0 0 1 1 1.5h3.25A1.75 1.75 0 0 1 15 4.25V5.5z" :fill="FRACTIONS[fraction]" />
    </svg>
    <span class="min-w-0 break-words">{{ label || t(`waste.fraction.${fraction}`) }}</span>
  </span>
</template>
