<script setup lang="ts">
/** One notification of the bell or the full list; a waiting swap addressed to me gets buttons. */
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import UiButton from '@/components/ui/UiButton.vue'
import { moment } from '@/lib/format'
import { useNotificationsStore, type Notification } from '@/stores/notifications'

const props = defineProps<{ item: Notification }>()
const emit = defineEmits<{ open: []; decide: [accept: boolean] }>()
const { t } = useI18n()
const store = useNotificationsStore()
const waiting = computed(() => store.canDecide(props.item))
</script>

<template>
  <li class="px-2 py-3" :class="item.is_read ? '' : 'bg-tint'">
    <button type="button" class="block w-full text-left" @click="emit('open')">
      <span class="block text-sm font-medium">{{ item.title }}</span>
      <span class="mt-0.5 block text-sm whitespace-pre-line text-muted">{{ item.body }}</span>
      <span class="mt-1 block text-xs text-muted">{{ moment(item.created_at) }}</span>
    </button>
    <div v-if="waiting" class="mt-2 flex gap-2">
      <UiButton size="sm" @click="emit('decide', true)">
        {{ t('notifications.accept') }}
      </UiButton>
      <UiButton size="sm" variant="outline" @click="emit('decide', false)">
        {{ t('notifications.reject') }}
      </UiButton>
    </div>
  </li>
</template>
