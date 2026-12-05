## Agent skills

### Issue tracker

Issues and specs are tracked in GitHub Issues. See `docs/agents/issue-tracker.md`.

### Triage labels

Triage uses the five default canonical labels. See `docs/agents/triage-labels.md`.

## Working in goods

### Where things are

- `GLOSSARY.md`: the domain language. Name things with its terms, in code, tests and commit messages, and avoid the synonyms it lists under _Avoid_.
- `docs/adr/`: the decisions. Read the ADRs for the area you touch. A change that contradicts one needs a new ADR, decided by a person.
- `docs/agents/domain.md`: how the skills use the glossary and the ADRs.
- `docs/design.md`: the support agent's design, for anything in `apps/agent`, `packages/agent-core`, `evals` or the support routes. Read its Contents, then only the sections your change touches.
- `docs/runbooks/` and `docs/architecture/`: how the store runs locally.
- `.factory/CODING_STANDARDS.md`: how code here is written. The factory's reviewer holds every branch to it.

### Checks the pre-commit hook doesn't run

Run `pnpm build` if you change build configuration, `apps/storefront/next.config.js`, `apps/backend/medusa-config.ts` or a package's exports. CI's `backup` job and `infra/postgres/test.sh` need Docker: leave them to CI when you have none.

Changing turbo config: read `node_modules/turbo/docs/README.md` first.

### Commits

Conventional Commits: `type(scope): subject`. The type is `feat`, `fix`, `test`, `refactor`, `docs`, `ci` or `chore`. The scope is the area: `backend`, `storefront`, `agent`, `agent-core`, `evals`, `contracts`, `compose`, `seed`, `scripts`, `factory`, or the docs folder for `docs`. The subject is plain words, lowercase, with no full stop. One logical change per commit, split by type. Pull requests are merged with Rebase and merge, so each commit reaches the changelog (see `docs/runbooks/deploy-and-rollback.md`).
