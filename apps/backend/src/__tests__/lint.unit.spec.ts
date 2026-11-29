// The coding standards' TypeScript rules, checked through the backend's own
// ESLint config: `pnpm lint` must fail on each pattern in this app.
import path from 'node:path'

import { ESLint } from 'eslint'

const BACKEND = path.join(__dirname, '..', '..')

async function ruleIdsFor(code: string): Promise<string[]> {
  const eslint = new ESLint({ cwd: BACKEND })
  const [result] = await eslint.lintText(code, {
    filePath: path.join(BACKEND, 'src/lib/standards-example.ts'),
  })
  return result.messages
    .filter((message) => message.severity === 2)
    .map((message) => message.ruleId ?? message.message)
}

describe("the backend's lint", () => {
  it('fails on an any type', async () => {
    const ruleIds = await ruleIdsFor('export const value: any = 1\n')

    expect(ruleIds).toEqual(['@typescript-eslint/no-explicit-any'])
  })

  it('fails on an enum', async () => {
    const ruleIds = await ruleIdsFor('export enum View {\n  Login,\n}\n')

    expect(ruleIds).toEqual(['no-restricted-syntax'])
  })

  it('fails on a non-null assertion', async () => {
    const ruleIds = await ruleIdsFor(
      'export const first = (items: string[] | undefined) => items!\n'
    )

    expect(ruleIds).toEqual(['@typescript-eslint/no-non-null-assertion'])
  })

  it('fails on an as cast', async () => {
    const ruleIds = await ruleIdsFor(
      'export const size = (value: unknown) => (value as string).length\n'
    )

    expect(ruleIds).toEqual(['no-restricted-syntax'])
  })

  it('passes an as const', async () => {
    const ruleIds = await ruleIdsFor("export const views = ['login'] as const\n")

    expect(ruleIds).toEqual([])
  })

  it('fails on a nested ternary', async () => {
    const ruleIds = await ruleIdsFor(
      "export const sign = (n: number) => (n > 0 ? '+' : n < 0 ? '-' : '0')\n"
    )

    expect(ruleIds).toEqual(['no-nested-ternary'])
  })
})
