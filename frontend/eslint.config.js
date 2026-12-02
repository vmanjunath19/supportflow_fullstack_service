import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
    rules: {
      // Allow standard React data-fetching & modal/route reset patterns inside useEffect
      'react-hooks/set-state-in-effect': 'off',
      // Allow Date.now() SLA deadline checks during render
      'react-hooks/purity': 'off',
      // Allow React Hook Form watch() without React Compiler warnings
      'react-hooks/incompatible-library': 'off',
    },
  },
])