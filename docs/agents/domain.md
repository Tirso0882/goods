# Domain docs

How the skills use goods' domain docs.

## Before exploring, read these

- `GLOSSARY.md` at the repo root.
- `docs/adr/`: the ADRs that touch the area you're about to work in.

## Use the glossary's words

When your output names a domain concept (an issue title, a refactor proposal, a hypothesis, a test name), use the term `GLOSSARY.md` defines. Don't drift to the synonyms it lists under _Avoid_.

A concept the glossary lacks is either invented language (rename it) or a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an ADR, say so rather than silently overriding it:

> _Contradicts ADR 0008 (write policy in code), but worth reopening because…_
