# Release sign-off

> **Objective.** Record a documented release approval, given by someone other than the author of the change, that judges whether the release is ready for production.
> **Phase.** Deploy.

## When this applies

Before each production release, and when a hotfix skips part of the normal flow.

## Principles

- **Approval is a decision, not a stamp.** A passing pipeline is necessary but not enough. Someone judges readiness and owns the decision.
- **The approver is not the author.** This is what makes the approval an independent control.
- **The decision can be found later.** Approver, evidence and date are kept where they can be checked months after.

## Control points

- [ ] **sign-off-01 (MUST)** — Every production release has a documented sign-off that records the approver, their role, the decision and the date. → `k-release-signoff`
- [ ] **sign-off-02 (MUST)** — The release approver is not the sole author of the changes in the release. → `k-release-signoff`
- [ ] **sign-off-03 (MUST)** — The release process defines quality gates and a documented sign-off, and assigns a version to the build. → `k-release-record`
