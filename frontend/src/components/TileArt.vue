<script setup lang="ts">
/** The drawings of the dashboard (mockup of stage 13), flat, in the colours of the logo. They stand
 *  on the lower edge of their tile and are the same in both themes: colours of their own. The cord
 *  of the lamp goes on over its upper edge: the tile clips it, however high it is. */
export type Art = 'bag' | 'bucket' | 'bins' | 'tap' | 'lamp'

defineProps<{ art: Art }>()

const BINS = [
  { x: 1, fill: '#2160d3', shade: '#17408f' },
  { x: 46, fill: '#ffcc2e', shade: '#c48f00' },
  { x: 91, fill: '#1f8a57', shade: '#14603c' },
]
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
  <!-- Paper, plastic and glass, each with what goes into it -->
  <svg v-else-if="art === 'bins'" viewBox="0 0 132 112" aria-hidden="true">
    <path d="m8 17 16-5 9 34H15z" fill="#fff" />
    <path d="m14 23 8-2.5M15.8 29l8-2.5M17.5 35l8-2.5" stroke="#a4ceff" stroke-width="2.4" stroke-linecap="round" />
    <path d="m26 22 10 2-3 22h-9z" fill="#ffd75e" />
    <g transform="rotate(8 66 40)">
      <path d="M63 14h6v3c0 3 5 4 5 9v24H58V26c0-5 5-6 5-9z" fill="#a4ceff" />
      <path d="M58 30h16v8H58z" fill="#fff" />
      <rect x="62" y="8" width="8" height="6" rx="1.5" fill="#ff5a3c" />
    </g>
    <g transform="rotate(-9 111 40)">
      <path d="M108 4h6v14c0 4 5 5 5 11v21h-16V29c0-6 5-7 5-11z" fill="#7fd6a4" />
      <path d="M103 32h16v7h-16z" fill="#fff" />
      <rect x="107" y="3" width="8" height="5" rx="1.5" fill="#ffd75e" />
    </g>
    <path v-for="x in [8, 26, 53, 71, 98, 116]" :key="x" :d="`M${x} 98h8v14h-8z`" fill="#3b0f1c" />
    <g v-for="bin in BINS" :key="bin.x" :transform="`translate(${bin.x} 0)`">
      <path d="M3 44h34l-3.2 57.3a5 5 0 0 1-5 4.7H11.2a5 5 0 0 1-5-4.7z" :fill="bin.fill" />
      <path d="M28 44h9l-3.2 57.3a5 5 0 0 1-5 4.7H25z" :fill="bin.shade" fill-opacity=".45" />
      <rect x="1" y="42" width="38" height="6" rx="3" :fill="bin.shade" />
      <path d="M11 60h11" stroke="#fff" stroke-width="5" stroke-linecap="round" />
    </g>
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
