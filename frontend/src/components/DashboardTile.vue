<script setup lang="ts">
/** A tile of the dashboard in the colour of its section: what it is about, the one thing to know
 *  now, a few words more (the slot), and a drawing on the lower edge. The link covers the whole
 *  tile; a link in the slot has to be `relative` to stay on top of it. */
import TileArt, { type Art } from '@/components/TileArt.vue'
import UiSkeleton from '@/components/ui/UiSkeleton.vue'

defineProps<{ title: string; section: 'expenses' | 'cleaning' | 'waste' | 'maintenance'; headline: string; to: string; link: string; loading: boolean }>()

/** Whole class names: Tailwind finds them in the source. */
const LOOK: Record<string, { tile: string; art: Art }> = {
  expenses: { tile: 'bg-tile-expenses', art: 'bag' },
  cleaning: { tile: 'bg-tile-cleaning', art: 'bucket' },
  waste: { tile: 'bg-tile-waste', art: 'bins' },
  maintenance: { tile: 'bg-tile-maintenance', art: 'tap' },
}
</script>

<template>
  <section class="group card-fill relative flex min-h-44 flex-col items-start overflow-hidden p-5 sm:not-only:min-h-80" :class="LOOK[section]?.tile">
    <h2 class="text-sm font-semibold">
      {{ title }}
    </h2>
    <div v-if="loading" class="mt-2 flex w-full flex-col gap-2">
      <UiSkeleton height="1.5rem" />
      <UiSkeleton width="60%" />
    </div>
    <div v-else class="flex w-full flex-col items-start gap-1.5 pr-28 text-sm sm:group-not-only:pr-0">
      <p class="mt-0.5 text-xl leading-tight font-extrabold tracking-tight text-balance break-words first-letter:uppercase">
        {{ headline }}
      </p>
      <slot />
      <RouterLink
        :to="to"
        class="mt-1 font-semibold underline underline-offset-4 after:absolute after:inset-0 after:rounded-2xl hover:decoration-2 focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-accent focus-visible:after:ring-inset"
      >
        {{ link }}
      </RouterLink>
    </div>
    <!-- The tap comes out of the wall: the left one, on a phone the right one -->
    <TileArt
      :art="LOOK[section]!.art"
      class="pointer-events-none absolute bottom-0 h-24 w-auto sm:h-36 sm:group-not-only:static sm:group-not-only:mt-auto sm:group-not-only:-mb-5 sm:group-not-only:pt-4"
      :class="section === 'maintenance' ? 'right-0 -scale-x-100 sm:group-not-only:-ml-5 sm:group-not-only:scale-x-100' : 'right-4 sm:group-not-only:self-center'"
    />
  </section>
</template>
