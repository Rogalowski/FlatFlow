<script setup lang="ts">
/** The drawings of the dashboard (mockup of stage 13), flat, in the colours of the logo. They stand
 *  on the lower edge of their tile and are the same in both themes: colours of their own. The cord
 *  of the lamp goes on over its upper edge: the tile clips it, however high it is. */
export type Art = 'bag' | 'bucket' | 'bins' | 'tap' | 'lamp'

defineProps<{ art: Art }>()
</script>

<template>
  <svg v-if="art === 'bag'" viewBox="0 0 110 104" aria-hidden="true">
    <path d="M70 12h12v12l6 10v26H64V34l6-10z" fill="#a4ceff" />
    <rect x="24" y="2" width="17" height="60" rx="8.5" fill="#d9772f" transform="rotate(-14 32 32)" />
    <path d="m24 18 12-7M27 30l12-7M30 42l12-7" stroke="#ffd75e" stroke-width="3" stroke-linecap="round" />
    <circle cx="54" cy="42" r="16" fill="#ff5a3c" />
    <path d="M8 46h92v58H8z" fill="#3b0f1c" />
    <path d="M38 60a16 16 0 0 0 32 0" fill="none" stroke="#ffb8ce" stroke-width="5" stroke-linecap="round" />
  </svg>
  <svg v-else-if="art === 'bucket'" viewBox="0 0 116 130" aria-hidden="true">
    <path d="M78 58 102 6" stroke="#ffd75e" stroke-width="8" stroke-linecap="round" />
    <g fill="#fff">
      <circle cx="40" cy="50" r="14" /><circle cx="60" cy="42" r="17" /><circle cx="78" cy="52" r="12" />
      <circle cx="24" cy="26" r="5" /><circle cx="39" cy="15" r="3.5" />
    </g>
    <path d="M18 64h80l-11 66H29z" fill="#ff5a3c" />
    <path d="M26 68c0 38 64 38 64 0" fill="none" stroke="#3b0f1c" stroke-width="5" />
    <rect x="12" y="56" width="92" height="12" rx="6" fill="#3b0f1c" />
  </svg>
  <svg v-else-if="art === 'bins'" viewBox="0 0 132 112" aria-hidden="true">
    <path d="m14 22 24-6 5 24H16z" fill="#fff" />
    <rect x="2" y="12" width="44" height="9" rx="2" fill="#17408f" transform="rotate(-18 24 16)" />
    <path d="M6 40h36v72H6z" fill="#2160d3" />
    <path d="M48 40h36v72H48z" fill="#ffcc2e" />
    <path d="M90 40h36v72H90z" fill="#1f8a57" />
    <rect x="45" y="32" width="42" height="9" rx="2" fill="#c48f00" />
    <rect x="87" y="32" width="42" height="9" rx="2" fill="#14603c" />
    <path d="M17 58h14M59 58h14M101 58h14" stroke="#fff" stroke-width="5" stroke-linecap="round" />
  </svg>
  <svg v-else-if="art === 'tap'" viewBox="0 0 150 126" aria-hidden="true">
    <path d="M58 18h14v26H58z" fill="#fff" />
    <rect x="40" y="6" width="50" height="14" rx="7" fill="#3b0f1c" />
    <path d="M0 40h94a30 30 0 0 1 30 30v10H98V74a8 8 0 0 0-8-8H0z" fill="#fff" />
    <rect x="94" y="79" width="34" height="9" rx="2" fill="#3b0f1c" />
    <path d="M111 96c6 8 9 12 9 17a9 9 0 0 1-18 0c0-5 3-9 9-17z" fill="#a4ceff" />
  </svg>
  <svg v-else viewBox="0 0 150 176" class="overflow-visible" aria-hidden="true">
    <path d="M73-600h4V60h-4z" fill="#ffb8ce" />
    <path d="M30 100h90l28 76H2z" fill="#ffd75e" />
    <path d="M60 100a15 15 0 0 0 30 0z" fill="#fff" />
    <path d="M30 100a45 45 0 0 1 90 0z" fill="#ff5a3c" />
  </svg>
</template>
