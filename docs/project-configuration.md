# Project configuration

Fields marked `BLOCKED` are undecided. Do not perform steps that depend on them.

```text
Repository path: goods (see docs/adr/0001-goods-is-the-single-project-repo.md)
Product category: Jewelry, without watches, imported from China; supplier not chosen yet; storefront reference: https://bamoer.com/ (see docs/adr/0002-product-category-is-jewelry.md)
Repository visibility: Public (made public on 6 October 2026)
License: MIT (LICENSE)
Laptop: MSI with NVIDIA RTX 4070 from 13 October 2026 (#48). Until then a MacBook Pro M3 Pro on macOS 26.7 (arm64), zsh, Docker Desktop engine 29.8.2, no NVIDIA GPU
Laptop operating system: BLOCKED (record on the MSI; planned: Windows 11 with WSL 2 Ubuntu)
Docker runtime: BLOCKED (planned: Docker Desktop with the WSL 2 backend)
GPU confirmed by nvidia-smi: BLOCKED (record model, driver, CUDA version and VRAM on the MSI)
Node version: 24 LTS (major pinned in .nvmrc; images run v24.22.2), switched automatically by fnm 1.39.0
Package manager and version: pnpm 10.33.2, pinned by packageManager in the root package.json and enabled with corepack (Medusa 2.21.2 monorepo from create-medusa-app)
Python version: 3.12 (3.12.13 via uv), pinned in .python-version
Hosted model provider: Amazon Bedrock, eu-central-1, through LiteLLM (AWS account opened on 14 November 2026)
Primary model: Claude Sonnet 5.5 if the AWS account is granted it, otherwise Claude Sonnet 5 (EU cross-region inference profile); no sampling parameters, effort level medium (see docs/design.md, Budgets)
Embedding model: BLOCKED
Monthly model budget: 20 USD, enforced on the agent's LiteLLM key, with an AWS budget alert behind it; revisit at Step 4
Hosting provider, region and plan: None until the store is mature: everything runs locally in Docker Compose. Pre-production, then production, on one EU host chosen in a new ADR at the go-live gate. Railway hosted the test store until the account was deleted on 7 November 2026 (see docs/adr/0016-the-store-is-built-locally-until-it-is-mature.md)
Domain: redkraken.tech, storefront at www.redkraken.tech; the other hostnames are set in #16
Object storage provider: Cloudflare R2, EU jurisdiction buckets, separate buckets for Medusa files and backups, when hosting returns; whether the October buckets still exist is unconfirmed (see docs/adr/0006-railway-hosts-the-test-store.md and docs/adr/0016-the-store-is-built-locally-until-it-is-mature.md)
Fulfillment: self-packed and self-shipped, with labels bought by API behind one shipping port (see docs/adr/0018-the-shop-fulfills-orders-itself-with-api-labels.md)
Transactional email provider: BLOCKED (contact address: tirso.gomez@redkraken.tech)
Data retention period for conversations: provisional until the lawyer confirms: transcripts 12 months; verifications, tool executions and approvals 6 years with minimal personal data (see docs/design.md)
Remote: https://github.com/Tirso0882/goods (public), default branch main
Default branch protection enabled: Yes (main: PR required with 0 approvals, applies to admins, no force pushes, no deletion; required checks commits, format, lint, typecheck, test, build, backup and agent)
Merge methods: rebase only; squash off, because it lists a change under the PR title only and skips the `commits` check; merge commits off, because release-please lists a merge commit's PR title as a second commit (docs/runbooks/deploy-and-rollback.md)
Auto-merge: Allowed, used only by .github/workflows/dependabot-auto-merge.yml for Dependabot's patch updates, including the grouped security updates, never for @medusajs packages
Secret scanning: Enabled, with push protection
```

## Generated stack versions

Recorded on 9 October 2026 from the scaffold in #4. Package versions are the installed ones, read from `node_modules`.

| Part | Version |
| --- | --- |
| Node | v24.21.0 |
| pnpm | 10.33.2 |
| PostgreSQL (Docker image `pgvector/pgvector:pg17`) | 17.11, pgvector 0.8.7 |
| Redis (Docker image `redis:8-alpine`) | 8.10.2 |
| Medusa (`@medusajs/medusa`, backend) | 2.21.2 |
| Medusa JS SDK (`@medusajs/js-sdk`, storefront) | 2.21.2 |
| Next.js (storefront) | 15.5.24 |
| React (storefront) | 19.0.5 |
| React (backend admin) | 18.3.1 |
| TypeScript (both apps) | 5.9.3 |

Lockfiles: `pnpm-lock.yaml` at the root is the only package lockfile. pnpm workspaces keep one lockfile for the whole repo, so the apps have none of their own. It is committed.
