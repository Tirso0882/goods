// The backend's lint: Medusa's rules and the coding standards' TypeScript rules.
import { defineConfig } from 'eslint/config'
import medusa from '@medusajs/eslint-plugin'

import { codingStandards, typescriptEslintPlugin } from '../../eslint.config'

export default defineConfig([
  ...medusa.configs.recommended,
  typescriptEslintPlugin,
  codingStandards,
])
