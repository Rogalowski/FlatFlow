<script setup lang="ts">
/**
 * "Change history" of a module (purchases, maintenance), folded: loads on the first unfold, then
 * page by page while scrolling. An entry is one line, wrapped only when it does not fit: who, what
 * happened to what, the fields with the old and the new value (a deleted object keeps its last
 * values) and when.
 */
import { ChevronDown, History } from '@lucide/vue'
import { computed, ref, useId, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import { api, call, type Schemas } from '@/api/client'
import LoadMore from '@/components/LoadMore.vue'
import PersonBadge from '@/components/PersonBadge.vue'
import { isLocale } from '@/i18n'
import { errorMessage } from '@/lib/feedback'
import { day, money, moment } from '@/lib/format'
import { usePages } from '@/lib/usePages'
import { useSessionStore } from '@/stores/session'

type Entry = Schemas['AuditOut']
type Module = 'EXPENSES' | 'MAINTENANCE'

const props = withDefaults(
  defineProps<{
    module: Module
    objectId?: number | null
    action?: 'DONE' | null
    title?: string
    version?: number
    /** Inside a card: no own frame. */
    plain?: boolean
  }>(),
  { objectId: null, action: null, title: '', version: 0, plain: false },
)

const { t, te, locale } = useI18n()
const session = useSessionStore()
const lang = computed(() => (isLocale(locale.value) ? locale.value : 'pl'))
const open = ref(false)
const bodyId = useId()
const DASH = '\u2014'

const pages = usePages((cursor) =>
  call(
    api.GET('/api/apartments/{apartment_id}/audit/', {
      params: {
        path: { apartment_id: session.apartmentId! },
        query: {
          module: props.module,
          page_size: 10,
          ...(props.objectId !== null ? { object_id: props.objectId } : {}),
          ...(props.action ? { action: props.action } : {}),
          ...(cursor ? { cursor } : {}),
        },
      },
    }),
  ),
)

function toggle() {
  open.value = !open.value
  if (open.value) void pages.reset()
}

// A change on the page (a new purchase) or another apartment: read again when open
watch([() => props.version, () => session.apartmentId], () => {
  if (open.value) void pages.reset()
})

function value(entry: Entry, field: string, raw: unknown): string {
  if (raw === null || raw === undefined || raw === '') return DASH
  switch (field) {
    case 'amount':
      return money(String(raw), lang.value)
    case 'expense_date':
    case 'last_done_date':
    case 'done_on':
      return day(String(raw))
    case 'paid_by_id':
      return entry.people[String(raw)] ?? DASH
    case 'entry_type':
      return t(`expenses.type.${String(raw)}`)
    case 'interval_days':
      return t('maintenance.every', Number(raw))
    case 'notify_email_enabled':
      return raw ? t('common.yes') : t('common.no')
    default:
      return String(raw)
  }
}

function fieldName(field: string): string {
  return te(`audit.field.${field}`) ? t(`audit.field.${field}`) : field
}

/** The fields of an entry: created → the new value, deleted → the old one, else old → new. The
 *  name of a created or deleted object is its label already. */
function fields(entry: Entry): { field: string; text: string }[] {
  return Object.entries(entry.changes)
    .map(([field, [before, after]]) => {
      const text =
        entry.action === 'CREATED' || entry.action === 'DONE'
          ? value(entry, field, after)
          : entry.action === 'DELETED'
            ? value(entry, field, before)
            : `${value(entry, field, before)} → ${value(entry, field, after)}`
      return { field: fieldName(field), text }
    })
    .filter(({ text }) => text !== entry.object_label)
}

function label(entry: Entry): string {
  return entry.object_label || t(`audit.object.${entry.module}`)
}
</script>

<template>
  <section :class="plain ? 'border-t border-line' : 'card'">
    <button
      type="button"
      class="flex w-full items-center gap-2 text-left font-semibold text-brand"
      :class="plain ? 'py-2 text-sm' : 'px-5 py-3'"
      :aria-expanded="open"
      :aria-controls="bodyId"
      @click="toggle"
    >
      <History class="size-4 text-accent" />
      <span class="mr-auto">{{ title || t('audit.title') }}</span>
      <ChevronDown class="size-4 transition-transform" :class="open ? 'rotate-180' : ''" />
    </button>
    <div v-if="open" :id="bodyId" class="border-t border-line pb-2" :class="plain ? '' : 'px-5'">
      <p v-if="!pages.items.value.length && pages.loading.value" class="py-4 text-sm text-muted">
        {{ t('common.loading') }}
      </p>
      <p v-else-if="!pages.items.value.length && pages.finished.value" class="py-4 text-sm text-muted">
        {{ t('audit.empty') }}
      </p>
      <ol class="divide-y divide-line">
        <li v-for="entry in pages.items.value" :key="entry.id" class="flex flex-wrap items-center gap-x-3 gap-y-0.5 py-1.5 text-sm">
          <PersonBadge :name="entry.actor_name" :color="entry.actor_color" />
          <!-- The title of a list of one kind of change of one item says both -->
          <span v-if="!action" class="min-w-0 break-words">
            <span class="font-medium">{{ t(`audit.action.${entry.action}`) }}</span> {{ label(entry) }}
          </span>
          <span v-for="f in fields(entry)" :key="f.field" class="num min-w-0 text-xs break-words">
            <span class="text-muted">{{ f.field }}:</span> {{ f.text }}
          </span>
          <time :datetime="entry.created_at" class="num ml-auto text-xs text-muted">{{ moment(entry.created_at) }}</time>
        </li>
      </ol>
      <p v-if="pages.error.value" class="pt-2 text-sm text-alert">
        {{ errorMessage(pages.error.value) }}
      </p>
      <LoadMore :loading="pages.loading.value" :finished="pages.finished.value" :failed="!!pages.error.value" @more="pages.more" />
    </div>
  </section>
</template>
