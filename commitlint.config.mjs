// The commit message rules, checked by the commit-msg hook (.husky/commit-msg)
// and by CI's `commits` job on every commit of a pull request. Pull requests
// are merged with Rebase and merge, so each commit reaches the changelog
// (docs/runbooks/deploy-and-rollback.md).
//
// The form is `type(scope): subject`:
// - type: one of `types` below.
// - scope: the area the commit changes, one of `scopes` below. Leave it out
//   for a change across the repo, such as CI or root tooling.
// - subject: plain words starting in lowercase (names keep their case), with
//   no full stop, saying what changes for the reader. No `(#issue)` suffix:
//   the pull request closes its issue.
//
// What commitlint can't check: one logical change per commit, split by type,
// so behaviour, its standalone tests and docs go in separate commits.

const types = ["feat", "fix", "test", "refactor", "docs", "ci", "chore"]

const scopes = [
  // Code and config areas.
  "backend",
  "storefront",
  "agent",
  "agent-core",
  "evals",
  "contracts",
  "compose",
  "seed",
  "scripts",
  "backup",
  "factory",
  // With `docs`: the folder under docs/, or `docs` for a file at its top.
  "docs",
  "adr",
  "agents",
  "architecture",
  "progress",
  "research",
  "runbooks",
  "verification",
  // Bots: Dependabot's prefix (.github/dependabot.yml) and release-please's
  // Release PR.
  "deps",
  "main",
]

export default {
  extends: ["@commitlint/config-conventional"],
  rules: {
    "type-enum": [2, "always", types],
    "scope-enum": [2, "always", scopes],
    // Dependabot's bodies carry long links.
    "body-max-line-length": [0],
    "footer-max-line-length": [0],
  },
}
