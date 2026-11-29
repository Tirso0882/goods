// The coding standards' TypeScript rules (.factory/CODING_STANDARDS.md), which
// each app's eslint.config.ts adds to its own, and the config for the repo root.
import type { Linter } from "eslint"
import { defineConfig } from "eslint/config"
import medusa from "@medusajs/eslint-plugin"
import tseslint from "typescript-eslint"

// A type assertion is an escape hatch, except `as const`, which only narrows.
const NOT_AS_CONST =
  ":not([typeAnnotation.type='TSTypeReference'][typeAnnotation.typeName.name='const'])"

/**
 * Registers the plugin the `@typescript-eslint/*` rules come from. The
 * storefront doesn't add it: next/typescript registers its own copy, and ESLint
 * refuses a second one under the same name.
 */
export const typescriptEslintPlugin: Linter.Config = {
  plugins: { "@typescript-eslint": tseslint.plugin },
}

/** Strict types, literal unions over enums, and no nested ternaries. */
export const codingStandards: Linter.Config = {
  files: ["**/*.{ts,tsx,mts,cts}"],
  rules: {
    "@typescript-eslint/no-explicit-any": "error",
    "@typescript-eslint/no-non-null-assertion": "error",
    "no-nested-ternary": "error",
    "no-restricted-syntax": [
      "error",
      {
        selector: "TSEnumDeclaration",
        message: "Use a union of string literals, not an enum.",
      },
      {
        selector: `TSAsExpression${NOT_AS_CONST}`,
        message:
          "Narrow with a type guard or a check, or parse at the boundary, instead of an `as` cast. `as const` is fine.",
      },
      {
        selector: `TSTypeAssertion${NOT_AS_CONST}`,
        message:
          "Narrow with a type guard or a check, or parse at the boundary, instead of a type assertion.",
      },
    ],
  },
}

export default defineConfig([
  ...medusa.configs.recommended,
  typescriptEslintPlugin,
  codingStandards,
])
