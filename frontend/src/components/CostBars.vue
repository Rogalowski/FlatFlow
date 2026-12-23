<script setup lang="ts">
/** The bars of the last months on the Strong tile: the newest in yellow, the amount over each one
 *  (whole zloty; the exact one in the tooltip and in `label`, the chart in words). */
const props = defineProps<{ bars: { month: string; text: string; cost: string | null; short: string }[]; label: string }>()

/** The amounts become numbers only to be drawn (design F4). */
function height(cost: string | null): string {
  const top = Math.max(...props.bars.map((b) => Number(b.cost ?? 0)))
  return top > 0 && cost !== null ? `calc((100% - 1.5rem) * ${Math.max(0, Number(cost)) / top})` : '0'
}
</script>

<template>
  <div class="flex gap-1.5 text-center text-xs sm:gap-2" role="img" :aria-label="label">
    <div v-for="(bar, i) in bars" :key="bar.month" class="flex min-w-0 flex-1 flex-col" :title="bar.text">
      <div class="flex min-h-0 flex-1 flex-col justify-end">
        <span class="num mb-1 leading-5" :class="i === bars.length - 1 ? 'font-bold' : ''">{{ bar.short }}</span>
        <span class="rounded-t-md" :class="i === bars.length - 1 ? 'bg-tone-billing' : 'bg-white/40'" :style="{ height: height(bar.cost) }" />
      </div>
      <span class="mt-1.5">{{ bar.month }}</span>
    </div>
  </div>
</template>
