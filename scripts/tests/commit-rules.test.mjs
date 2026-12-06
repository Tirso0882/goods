// The commit rules of commitlint.config.mjs, run through the commitlint the
// commit-msg hook and CI use. Run with
// `node --test scripts/tests/commit-rules.test.mjs`.
import { execFileSync } from "node:child_process"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import assert from "node:assert/strict"

const root = fileURLToPath(new URL("../..", import.meta.url))
const commitlint = `${root}node_modules/.bin/commitlint`

function accepted(message) {
  try {
    execFileSync(commitlint, ["--cwd", root], {
      input: message,
      stdio: ["pipe", "ignore", "ignore"],
    })
    return true
  } catch {
    return false
  }
}

const good = [
  "feat(storefront): show the delivery estimate on the product page",
  "fix(agent-core): stop the retry after the handoff",
  "docs(adr): record the commitlint decision",
  "docs(runbooks): explain the restore drill",
  "docs(docs): list agent among main's required checks",
  "ci: lint the commit messages of every pull request",
  "test(backup): restore a deleted file",
  // Dependabot and release-please.
  "chore(deps): bump the minor-and-patch group across 1 directory with 31 updates",
  "ci: bump the actions group with 2 updates",
  "chore(main): release 0.4.0",
  // Dependabot bodies carry long links.
  `chore(deps): bump turbo from 2.11.13 to 2.11.14\n\nBumps [turbo](https://github.com/vercel/turborepo) from 2.11.13 to 2.11.14.\n- [Release notes](https://github.com/vercel/turborepo/releases/tag/v2.11.14-and-a-long-tail-that-passes-a-hundred-characters)`,
]

const bad = [
  // No type.
  "Take the factory's checks and probes from the config (#227)",
  // A type outside the list.
  "build(sandcastle): make the factory a workspace package",
  "perf(backend): cache the product list",
  // A scope outside the list.
  "feat(sandcastle): run the planner",
  "fix(payments): round the tax",
  // The subject's form.
  "feat(backend): Add the label endpoint",
  "feat(backend): add the label endpoint.",
  "feat(backend):",
]

for (const message of good) {
  test(`accepts: ${message.split("\n")[0]}`, () => {
    assert.equal(accepted(message), true)
  })
}

for (const message of bad) {
  test(`refuses: ${message}`, () => {
    assert.equal(accepted(message), false)
  })
}
