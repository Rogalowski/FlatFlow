<script setup lang="ts">
/** The three cover themes of an apartment (design F7): own drawings in the FlatFlow palette. */
import { useId } from 'vue'

defineProps<{ theme: string }>()
// Several covers can be on one page (settings): each needs its own gradient id
const sky = `sky-${useId()}`
</script>

<template>
  <svg viewBox="0 0 800 200" preserveAspectRatio="xMidYMid slice" class="size-full" aria-hidden="true">
    <defs>
      <linearGradient :id="sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#E8F3EE" />
        <stop offset="1" stop-color="#F7F9F8" />
      </linearGradient>
    </defs>
    <rect width="800" height="200" :fill="`url(#${sky})`" />

    <g v-if="theme === 'FOREST_HOUSE'">
      <path d="M0 150 Q160 100 330 140 T800 120 V200 H0z" fill="#A3CDB7" />
      <path d="M0 175 Q220 140 470 168 T800 160 V200 H0z" fill="#74B091" />
      <g fill="#2D6A4F">
        <path d="M70 165 l22-60 22 60z" />
        <path d="M110 170 l18-48 18 48z" />
        <path d="M620 160 l24-66 24 66z" />
        <path d="M665 166 l18-50 18 50z" />
        <path d="M712 162 l20-56 20 56z" />
      </g>
      <g fill="#1B4332">
        <path d="M40 172 l16-44 16 44z" />
        <path d="M585 170 l16-42 16 42z" />
      </g>
      <rect x="340" y="110" width="120" height="66" fill="#FFFFFF" stroke="#1B4332" stroke-width="3" />
      <path d="M326 114 L400 66 L474 114z" fill="#1B4332" />
      <rect x="388" y="138" width="24" height="38" fill="#2D6A4F" />
      <rect x="352" y="126" width="24" height="20" fill="#E8F3EE" stroke="#1B4332" stroke-width="2" />
      <rect x="424" y="126" width="24" height="20" fill="#E8F3EE" stroke="#1B4332" stroke-width="2" />
    </g>

    <g v-else-if="theme === 'LOFT'">
      <rect x="0" y="176" width="800" height="24" fill="#C9D3CE" />
      <rect x="200" y="56" width="400" height="120" fill="#FFFFFF" stroke="#5C6B64" stroke-width="3" />
      <path d="M200 56 L260 30 L540 30 L600 56z" fill="#5C6B64" />
      <g fill="#E8F3EE" stroke="#1B4332" stroke-width="3">
        <path d="M236 160 V100 a28 28 0 0 1 56 0 V160z" />
        <path d="M322 160 V100 a28 28 0 0 1 56 0 V160z" />
        <path d="M422 160 V100 a28 28 0 0 1 56 0 V160z" />
        <path d="M508 160 V100 a28 28 0 0 1 56 0 V160z" />
      </g>
      <g stroke="#1B4332" stroke-width="2">
        <path d="M264 72 V160 M350 72 V160 M450 72 V160 M536 72 V160" />
        <path d="M236 128 H292 M322 128 H378 M422 128 H478 M508 128 H564" />
      </g>
      <g fill="#2D6A4F">
        <circle cx="150" cy="150" r="26" />
        <circle cx="660" cy="146" r="30" />
        <circle cx="700" cy="160" r="20" fill="#74B091" />
      </g>
      <rect x="146" y="160" width="8" height="16" fill="#5C6B64" />
      <rect x="656" y="160" width="8" height="16" fill="#5C6B64" />
    </g>

    <g v-else>
      <rect x="0" y="180" width="800" height="20" fill="#C9D3CE" />
      <rect x="120" y="110" width="90" height="70" fill="#E2E8E5" />
      <rect x="590" y="96" width="110" height="84" fill="#E2E8E5" />
      <rect x="330" y="20" width="140" height="160" fill="#FFFFFF" stroke="#1B4332" stroke-width="3" />
      <g fill="#E8F3EE" stroke="#2D6A4F" stroke-width="1.5">
        <rect v-for="(_, i) in 18" :key="i" :x="346 + (i % 3) * 40" :y="34 + Math.floor(i / 3) * 22" width="28" height="14" />
      </g>
      <rect x="386" y="156" width="28" height="24" fill="#1B4332" />
      <g fill="#2D6A4F">
        <circle cx="270" cy="160" r="22" />
        <circle cx="300" cy="168" r="14" fill="#74B091" />
        <circle cx="520" cy="158" r="24" />
        <circle cx="552" cy="168" r="15" fill="#74B091" />
      </g>
    </g>
  </svg>
</template>
