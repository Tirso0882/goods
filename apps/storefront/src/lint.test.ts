// The coding standards' TypeScript rules, checked through the storefront's own
// ESLint config: `pnpm lint` must fail on each pattern in this app.
import assert from "node:assert/strict"
import path from "node:path"
import { test } from "node:test"

import { ESLint } from "eslint"

const STOREFRONT = path.join(import.meta.dirname, "..")

async function ruleIdsFor(code: string): Promise<string[]> {
  const eslint = new ESLint({ cwd: STOREFRONT })
  const [result] = await eslint.lintText(code, {
    filePath: path.join(STOREFRONT, "src/lib/standards-example.ts"),
  })
  return result.messages
    .filter((message) => message.severity === 2)
    .map((message) => message.ruleId ?? message.message)
}

test("an any type fails the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor("export const value: any = 1\n")

  assert.deepEqual(ruleIds, ["@typescript-eslint/no-explicit-any"])
})

test("an enum fails the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor("export enum View {\n  Login,\n}\n")

  assert.deepEqual(ruleIds, ["no-restricted-syntax"])
})

test("a non-null assertion fails the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor(
    "export const first = (items: string[] | undefined) => items!\n"
  )

  assert.deepEqual(ruleIds, ["@typescript-eslint/no-non-null-assertion"])
})

test("an as cast fails the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor(
    "export const size = (value: unknown) => (value as string).length\n"
  )

  assert.deepEqual(ruleIds, ["no-restricted-syntax"])
})

test("an as const passes the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor('export const views = ["login"] as const\n')

  assert.deepEqual(ruleIds, [])
})

test("a nested ternary fails the storefront's lint", async () => {
  const ruleIds = await ruleIdsFor(
    'export const sign = (n: number) => (n > 0 ? "+" : n < 0 ? "-" : "0")\n'
  )

  assert.deepEqual(ruleIds, ["no-nested-ternary"])
})
