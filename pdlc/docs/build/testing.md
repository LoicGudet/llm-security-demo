# Testing

> **Objective.** Test each change, so that it ships with reviewed evidence that it was tested.
> **Phase.** Build.

## When this applies

When deciding what to test for a story or a fix, writing tests, and reviewing the tests of a pull request.

## Principles

- **A test names the property it protects.** It fails for that reason alone. A test that restates the implementation adds no evidence.
- **Test code is code.** It is reviewed, owned and stored like production code.

## Control points

- [ ] **testing-01 (MUST)** — For each story, the new and changed automated tests are reviewed in its pull request, and all automated tests pass before it merges. → `k-ci-workflow`, `k-merge-gate`
- [ ] **testing-02 (MUST)** — Security features have functional tests, and the test suite includes a test for each vulnerability reported before. → `k-tests-present`
- [ ] **testing-03 (MUST)** — QA validates each story: the test that validates it is written by QA, not by the developer who implemented the story. → `k-jira-start-gate`
- [ ] **testing-21 (SHOULD)** — Every test has a unique identifier, and its description and results are kept where any team member can reach them. → `k-criteria-test-ids`
