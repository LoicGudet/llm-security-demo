# Code review

> **Objective.** A person other than the author reviews every change before it merges to a protected branch.
> **Phase.** Build.

## When this applies

When opening, reviewing or merging a pull request, and when configuring the rules of a protected branch. It covers all types of change: application code, test code and documentation.

## Principles

- **A second pair of eyes catches what the author cannot see.** It also shares knowledge in the team.
- **Reviewers spend their time on judgment.** Checks a machine can run (build, tests) run first, so reviewers look at design, correctness and risk.
- **AI-assisted changes meet the same bar.** A diff produced with AI help is reviewed against the same criteria.

## Control points

- [ ] **code-review-01 (MUST)** — Every merge to a protected branch goes through a pull request with at least one approving review from someone other than the author. Required automated checks pass before it can merge, and direct commits to the branch are blocked. → `k-merge-gate`, `k-ruleset-file`
- [ ] **code-review-03 (MUST)** — Reviewers check each change against a checklist that fits its type. Riskier changes get a deeper review. → `k-pr-template`
