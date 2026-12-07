# AI-assistant conduct

> **Objective.** Set rules for AI coding assistants: which data they can read, and what people verify before AI-generated changes ship.
> **Phase.** Design.

## When this applies

When a team adopts an AI coding assistant, when its permissions change, or when a plugin or tool server is connected to it.

## Principles

- **People remain accountable for AI output.** AI authorship never lowers the review or security bar.
- **The assistant works from project context.** A written description of the project keeps its output consistent with the project's rules.

## Control points

- [ ] **ai-conduct-02 (MUST)** — The repository declares rules that keep secrets (credentials, private keys, `.env` files) out of the files the assistant can read. → `k-assistant-denies-secrets`
- [ ] **ai-conduct-03 (MUST)** — Every AI-generated change is read as a diff, run through the team's tests and revised until it meets the standard of hand-written code. It merges only with one approval from someone other than the author. → `k-assistant-tests-hook`, `k-merge-gate`
- [ ] **ai-conduct-50 (COULD)** — A `CLAUDE.md` file, or an equivalent, at the root of the repository states the project's purpose, conventions and sensitive areas. → `k-assistant-rules-file`
