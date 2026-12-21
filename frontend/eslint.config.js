import { defineConfigWithVueTs, vueTsConfigs } from '@vue/eslint-config-typescript'
import pluginVue from 'eslint-plugin-vue'

export default defineConfigWithVueTs(
  { name: 'app/files', files: ['**/*.{ts,mts,vue}'] },
  { name: 'app/ignores', ignores: ['dist/**', 'coverage/**', 'src/api/schema.d.ts'] },
  pluginVue.configs['flat/recommended'],
  vueTsConfigs.recommended,
  {
    name: 'app/rules',
    rules: {
      // Product rule 6: every text of the UI comes from vue-i18n (src/i18n/*.json); only
      // punctuation and symbols may stand in a template
      'vue/no-bare-strings-in-template': [
        'error',
        {
          allowlist: [
            '(', ')', ',', '.', '&', '+', '-', '=', '*', '/', '#', '%', '!', '?', ':', '[', ']', '{', '}',
            '<', '>', '|', '\u00b7', '\u2022', '\u2010', '\u2013', '\u2014', '\u2212', '\u2192', '\u2026',
          ],
          // Also the text props of the own components (header of UiDialog, placeholder…)
          attributes: {
            '/.+/': ['title', 'aria-label', 'aria-placeholder', 'aria-roledescription', 'aria-valuetext', 'label', 'header', 'placeholder', 'message', 'summary'],
            img: ['alt'],
          },
        },
      ],
      // Layout only: short attribute lists stay on one line
      'vue/max-attributes-per-line': 'off',
    },
  },
  {
    name: 'app/tests',
    files: ['src/**/*.spec.ts'],
    // Tests define small helper components inline
    rules: { 'vue/one-component-per-file': 'off' },
  },
)
