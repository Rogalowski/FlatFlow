<script setup lang="ts">
/** A duty: who and when; tick it off (assigned people or the owner), propose a swap, edit or delete. */
import UiButton from '@/components/ui/UiButton.vue'
import UiDialog from '@/components/ui/UiDialog.vue'
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import PersonBadge from '@/components/PersonBadge.vue'
import StatusTag from '@/components/StatusTag.vue'
import { addDays } from '@/lib/dates'
import { day, moment } from '@/lib/format'
import { useSessionStore } from '@/stores/session'
import type { Assignment } from '@/views/cleaning/cleaning'

const props = defineProps<{ assignment: Assignment | null }>()
const emit = defineEmits<{ close: []; status: [status: 'DONE' | 'PENDING']; swap: []; ask: []; unbook: []; edit: []; remove: [] }>()

const { t } = useI18n()
const session = useSessionStore()
const mine = computed(() => props.assignment?.users.some((u) => u.id === session.me?.id) ?? false)
/** My own booking, still open and only mine: I may call it off (H6 of stage 10). */
const myBooking = computed(() => {
  const a = props.assignment
  return !!a && a.booked_by_id === session.me?.id && a.status === 'PENDING' && a.users.length === 1 && mine.value
})
const booker = computed(() => props.assignment?.users.find((u) => u.id === props.assignment?.booked_by_id)?.display_name)
const when = computed(() => {
  const a = props.assignment
  if (!a) return ''
  return a.assigned_date ? day(a.assigned_date) : t('cleaning.week', { from: day(a.week_start), to: day(addDays(a.week_start, 6)) })
})
</script>

<template>
  <UiDialog :visible="assignment !== null" :header="assignment?.duty_name" width="sm" @update:visible="(open) => { if (!open) emit('close') }">
    <div v-if="assignment" class="flex flex-col gap-4">
      <dl class="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <dt class="text-muted">
          {{ t('cleaning.when') }}
        </dt>
        <dd>{{ when }}</dd>
        <dt class="text-muted">
          {{ t('cleaning.who') }}
        </dt>
        <dd class="flex flex-wrap gap-2">
          <PersonBadge
            v-for="u in assignment.users"
            :key="u.id"
            :name="u.display_name"
            :color="u.color_hex"
          />
        </dd>
        <dt class="text-muted">
          {{ t('cleaning.status') }}
        </dt>
        <dd>
          <StatusTag :status="assignment.status" />
          <span v-if="assignment.completed_at" class="ml-2 text-xs text-muted">{{ moment(assignment.completed_at) }}</span>
        </dd>
        <template v-if="assignment.note">
          <dt class="text-muted">
            {{ t('cleaning.note') }}
          </dt>
          <dd>{{ assignment.note }}</dd>
        </template>
      </dl>
      <p v-if="booker" class="-mt-2 text-xs text-muted">
        {{ t('cleaning.bookedBy', { name: booker }) }}
      </p>
      <div class="flex flex-wrap gap-2">
        <template v-if="mine || session.isOwner">
          <UiButton v-if="assignment.status !== 'DONE'" @click="emit('status', 'DONE')">
            {{ t('cleaning.markDone') }}
          </UiButton>
          <UiButton v-else variant="outline" @click="emit('status', 'PENDING')">
            {{ t('cleaning.markPending') }}
          </UiButton>
        </template>
        <UiButton v-if="mine && assignment.status === 'PENDING'" variant="outline" @click="emit('swap')">
          {{ t('cleaning.proposeSwap') }}
        </UiButton>
        <UiButton v-if="myBooking" variant="ghost" @click="emit('unbook')">
          {{ t('cleaning.unbook') }}
        </UiButton>
        <template v-if="session.isOwner">
          <UiButton v-if="assignment.status === 'PENDING'" variant="outline" @click="emit('ask')">
            {{ t('cleaning.ownerRequest') }}
          </UiButton>
          <UiButton variant="ghost" @click="emit('edit')">
            {{ t('common.edit') }}
          </UiButton>
          <UiButton variant="danger" @click="emit('remove')">
            {{ t('common.delete') }}
          </UiButton>
        </template>
      </div>
    </div>
  </UiDialog>
</template>
