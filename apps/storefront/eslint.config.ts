// The storefront's lint: Next's rules and the coding standards' TypeScript rules.
import { createRequire } from "node:module"
import path from "node:path"
import { fileURLToPath } from "node:url"

import { FlatCompat } from "@eslint/eslintrc"
import { defineConfig } from "eslint/config"

import { codingStandards } from "../../eslint.config"

// eslint-config-next 15 ships only the legacy format, so FlatCompat translates
// it. Its plugins are its own dependencies, so they resolve from its folder.
const nextConfig = createRequire(import.meta.url).resolve("eslint-config-next")
const compat = new FlatCompat({
  baseDirectory: path.dirname(fileURLToPath(import.meta.url)),
  resolvePluginsRelativeTo: path.dirname(nextConfig),
})

export default defineConfig([
  { ignores: [".next/**", "node_modules/**", "next-env.d.ts"] },
  ...compat.extends("next/core-web-vitals", "next/typescript"),
  codingStandards,
  {
    // The app's own config files are CommonJS: the package isn't an ES module.
    files: ["*.js", "*.cjs"],
    rules: { "@typescript-eslint/no-require-imports": "off" },
  },
  {
    rules: {
      "@typescript-eslint/no-unused-vars": [
        "error",
        {
          argsIgnorePattern: "^_",
          varsIgnorePattern: "^_",
          caughtErrorsIgnorePattern: "^_",
        },
      ],
    },
  },
])
