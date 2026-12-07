# Architecture

> **Objective.** Record significant architectural decisions as reviewed, durable documents, so the reasons survive changes in the team.
> **Phase.** Design.

## When this applies

When a change affects the architecture: a new framework, storage technology, protocol or external API, or a constraint that is hard to reverse. Threat analysis of the design is in [threat modeling](./threat-modeling.md).

## Principles

- **A decision is a recorded change.** It is written, reviewed and approved like code. The record lets a later reader judge whether the constraint still applies.
- **The record sits next to the code.** A reader of the code finds the reasons without asking.

## Control points

- [ ] **architecture-02 (MUST)** — Each architecture change is recorded in an Architecture Decision Record (ADR) with Status, Context, Decision and Consequences. → `k-adr-format`
- [ ] **architecture-20 (SHOULD)** — Each ADR is approved by someone other than its author before the decision is treated as accepted. → `k-adr-review`
- [ ] **architecture-50 (COULD)** — ADRs are stored under `docs/adr/` in the repository they govern. → `k-adr-location`
