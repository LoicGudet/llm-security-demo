# GitHub settings

`ruleset-production-merge-gate.json` documents the branch ruleset for the default branch: no deletion, no force push, one approval from someone other than the last pusher, code-owner review, resolved threads, and the required check `ci`.

Rulesets are not applied from this file. Apply them in the repository (or organisation) settings under Rules, or through the GitHub REST API, and keep this file in sync with what is applied.

The `ci` check is the aggregate job of `.github/workflows/ci.yml`. The ruleset can only require it after the workflow has run once.
