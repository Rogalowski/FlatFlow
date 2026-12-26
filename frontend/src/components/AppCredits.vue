<script setup lang="ts">
/** Where the app runs and who made it (F9 of stage 15). */
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <p class="flex flex-wrap justify-center gap-x-5 gap-y-1 text-xs text-muted">
    <a href="https://mikr.us" target="_blank" rel="noopener noreferrer" class="hover:text-brand hover:underline">{{ t('credits.hosting') }}</a>
    <a href="https://jrogow.mikrus.dev" target="_blank" rel="noopener noreferrer" class="hover:text-brand hover:underline">{{ t('credits.author') }}</a>
  </p>
</template>
