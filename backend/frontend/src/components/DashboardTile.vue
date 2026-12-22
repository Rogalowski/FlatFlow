<script setup lang="ts">
/** A dashboard tile: a heading (a link to the section when `to` is given), then the content. */
import { ChevronRight, type LucideIcon } from '@lucide/vue'
import { useI18n } from 'vue-i18n'

import UiSkeleton from '@/components/ui/UiSkeleton.vue'
import { errorMessage } from '@/lib/feedback'

defineProps<{ title: string; icon: LucideIcon; to?: string; loading: boolean; error: unknown }>()
const { t } = useI18n()
</script>

<template>
  <section class="card flex flex-col p-5">
    <RouterLink v-if="to" :to="to" class="mb-4 flex items-center gap-2 text-sm font-semibold text-forest hover:text-sage">
      <component :is="icon" class="size-5 text-sage" />
      {{ title }}
      <ChevronRight class="ml-auto size-4 text-muted" :aria-label="t('notifications.open')" />
    </RouterLink>
    <h2 v-else class="mb-4 flex items-center gap-2 text-sm font-semibold text-forest">
      <component :is="icon" class="size-5 text-sage" />
      {{ title }}
    </h2>
    <div v-if="loading" class="flex flex-col gap-2">
      <UiSkeleton height="1.5rem" />
      <UiSkeleton width="60%" />
    </div>
    <p v-else-if="error" class="text-sm text-alert">
      {{ errorMessage(error) }}
    </p>
    <div v-else>
      <slot />
    </div>
  </section>
</template>
