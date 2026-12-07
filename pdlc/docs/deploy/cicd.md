# CI/CD

> **Objective.** Every change to the default branch is gated by required checks that run in an automated pipeline.
> **Phase.** Deploy.

## When this applies

When setting up a pipeline, changing the rules of the protected branch, or changing the required checks.

## Principles

- **The pipeline is the gate, not the reviewer's memory.** Required checks enforce the rules, so nothing depends on someone remembering them.
- **Contributors can run what the pipeline runs.** A failure found locally costs less than one found in the pipeline.

## Control points

- [ ] **cicd-01 (MUST)** — Application builds run in an automated, repeatable pipeline, and its required checks block the merge when they fail. → `k-ci-workflow`, `k-merge-gate`, `k-ruleset-file`
- [ ] **cicd-20 (SHOULD)** — Contributors can reproduce the CI run locally. → `k-ci-parity`
