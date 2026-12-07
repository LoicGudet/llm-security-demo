# Tooling

The tooling covers the practices in [`../docs/`](../docs/README.md). A team that adopts the tooling meets the control points without building its own checks, and a report shows where the team stands.

## Three kinds of tooling

| Kind | What it does | Example in this branch |
| --- | --- | --- |
| Force config | A setting, ruleset or required check that blocks the wrong path. | The ruleset, the required check `ci`, the ADR gate. |
| Help comply | A template, a script or a hook that helps a person do the step and leave the expected artefact. | The pull request template, the Claude Code hooks. |
| Provide evidence | An audit that reads the sources and reports, per control point, whether it is met. | `audit/` and `report/`. |

Enforcement comes first. A gate that blocks the wrong path is more reliable than a report that finds it later. Where a gate allows exceptions, the audit also measures how often the practice is applied.

## Evidence classes

Each check states how far its result can be trusted.

| Class | Meaning |
| --- | --- |
| Verified | Read from a system of record, or enforced by a gate that blocks the wrong path. |
| Attested | An official report from an independent party, or a ticket reviewed and closed by a team independent of the one that did the work. |
| Indicator | A heuristic. It gives a level of confidence, not proof. It can be gamed or raise false alarms. |

A team's own statement is not evidence. Tooling on a developer's machine, such as a hook, helps people comply but never gives a Verified result, because it can be skipped. The Verified check for the same control point runs in CI or in the audit.

## What is where

GitHub and Claude Code read some files only from fixed paths, so the tools are not all in this folder.

| Tool | Where | Control points | Kind |
| --- | --- | --- | --- |
| Branch ruleset | [`github/`](github/README.md). Applied in the GitHub settings. | code-review-01, cicd-01 | Force config |
| Shared CI workflow | `.github/workflows/node-ci.yml`, called by `ci.yml` ([details](#github-workflows)). | cicd-01, testing-01, architecture-02 | Force config |
| Pull request template and code owners | `.github/` | code-review-03 | Help comply |
| Claude Code settings and hooks | `.claude/settings.json`, `scripts/hooks/`, `scripts/check-invariants.mjs` | ai-conduct-02, ai-conduct-03 | Help comply, and force in CI |
| Release workflow | `.github/workflows/release.yml` ([details](#github-workflows)) | sign-off-03 | Help comply |
| Jira workflow rules | Jira configuration, not in this repository | backlog-01, testing-03, sign-off-01, sign-off-02 | Force config |
| Audit | [`audit/`](audit/audit.py), checks in [`audit/checks.json`](audit/checks.json) | all | Provide evidence |
| Report | [`report/`](report/build_report.py) | all | Provide evidence |

## GitHub workflows

Four workflows sit in `.github/workflows/`. Two of them gate a merge, one records a release and one reports.

| Workflow | Trigger | Required by the ruleset | Control points |
| --- | --- | --- | --- |
| `ci.yml` | Pull request (opened, updated, reopened, edited, labelled) and push to `main` | Yes: the check `ci` | cicd-01, testing-01 |
| `node-ci.yml` | Called by `ci.yml` (`workflow_call`) | Through `ci` | cicd-01, testing-01, architecture-02 |
| `audit.yml` | Manual, push to `main`, and a pull request that touches the practices, the tooling, the CI, the assistant settings or the docs | No | All: it produces the report |
| `release.yml` | Manual, with a version | No | sign-off-03 |

### `ci.yml` and `node-ci.yml`

`node-ci.yml` holds the checks a Node project runs on a pull request. A reusable workflow must sit in `.github/workflows/`, without subdirectories, so it cannot live in this folder. `ci.yml` is the project's side: it passes the project's values as inputs and adds the aggregate job.

```
ci.yml
├── checks   → node-ci.yml (build, test, invariants, pr-title, adr-on-significant-path)
└── ci       → needs checks; succeeds only if checks succeeded
```

The ruleset requires one check, named `ci`. The aggregate job is defined in the caller so that this name does not depend on the job names of the shared workflow. A skipped job in the shared workflow does not make `ci` fail; a failed one does.

Jobs of `node-ci.yml`:

| Job | Runs when | What it does | What it blocks |
| --- | --- | --- | --- |
| `build` | Always | `npm ci`, `npm run check` (types), `npm run build` | A change that does not type-check or build |
| `test` | Always | `npm ci`, `npm test` | A change that fails the tests |
| `invariants` | `invariant-script` is set | Runs the script. In this project it fails when a tool schema takes an identity or a price parameter | A change that breaks a security invariant |
| `pr-title` | Pull requests | Matches the title against `pr-title-pattern` | A title that does not carry the type and the ticket |
| `adr-on-significant-path` | Pull requests, when `significant-paths` is set | Fails when the diff touches a significant path and nothing under `adr-dir` changed, unless the label `no-adr` is set | A change to a guard or a tool with no recorded decision |

Inputs of `node-ci.yml`:

| Input | Default | Meaning |
| --- | --- | --- |
| `node-version` | `22` | Node version for all jobs |
| `build-env` | empty | `KEY=VALUE` lines set for the build, for variables the build needs but does not use |
| `invariant-script` | empty | Script that checks the project's invariants. Empty skips the job |
| `significant-paths` | empty | Space-separated glob patterns. A change on one of them needs an ADR change. Empty skips the job |
| `adr-dir` | `docs/adr/` | Where the ADRs are |
| `pr-title-pattern` | `^(feature\|bug\|maintenance): [A-Z][A-Z0-9]+-[0-9]+: .+` | Extended regular expression for the title |

The `no-adr` label is an exception that stays visible on the pull request. `ci.yml` also runs when a label is added or removed, so that adding `no-adr` re-runs the gate.

To adopt the workflow in another project, create a `ci.yml` that calls it with that project's inputs and keeps the aggregate job named `ci`. Here the caller uses a local path (`./.github/workflows/node-ci.yml`). A team with several projects would keep the workflow in one shared repository and reference it as `owner/repo/.github/workflows/node-ci.yml@ref`, pinned to a tag.

### `audit.yml`

Runs the tests of the tooling, the audit and the report builder, in this order. The report and upload steps run even if an earlier step failed, so a failing control point does not hide the report.

| Step | Output |
| --- | --- |
| Tests of the tooling (pytest, through `uv`) | Fails the job if a check and a control point do not match |
| Audit | `results.json`. The step fails if a control point fails |
| Report | `report.html`, and the summary table in the job summary |
| Upload | The artifact `compliance-report`, with `results.json` and `report.html` |

The workflow is not a required check: the report shows where the team stands, and the ruleset enforces. Links in the report point to the files at the commit that was audited.

### `release.yml`

Started by hand with a version. It runs the type check, the invariant script, the build and the tests in parallel. The `record` job runs even if one of them failed and writes `release-record.json`: version, commit, date, link to the run, the result of each job, and the known residual risks section of the threat model. The record is uploaded as the artifact `release-record`. It records the version and the gate results; it does not approve a release.

## Audit and report

```bash
python3 pdlc/tooling/audit/audit.py --out results.json                        # repository files only
GITHUB_TOKEN=$(gh auth token) python3 pdlc/tooling/audit/audit.py --out results.json [--branch NAME]   # with GitHub
python3 pdlc/tooling/report/build_report.py results.json report.html
uv run --with pytest python -m pytest pdlc/tooling/tests
```

Python 3.12 and the standard library only. The `audit` workflow runs the same steps in GitHub Actions. `build_report.py` takes `--link-base URL` (links to files point to the URL instead of being relative) and `--summary FILE` (the summary table in Markdown).

- A check reads one source and has an evidence class. Each check has a condition, a description of how it works, and how to fix it, in [`audit/checks.json`](audit/checks.json).
- Verified and Attested checks give `pass`, `fail` or `n/a`. A control point passes when all of them pass; the worst result wins.
- Indicator checks give the list of values measured, or `n/a`. They never decide: a control point that has only Indicators shows its values.
- `n/a` means not available: the source is not connected, the data is missing, or it is outside what the sources can show. It is a gap in the audit, not a finding about the team. The report gives the reason and how to fix it.
- A test fails if a check names a control point that no page has, or if a control point has no check.

`report/sample/report.html` is the report of this repository. It is a single HTML file: download it and open it in a browser. The Explain button of a control point opens the checks behind it: condition, how the check works, result, evidence and how to fix. Its links point to the files on the branch `demo/practices-train-booking`.

## Limits of the demo

- Two sources are connected. Repository files always. GitHub when `GITHUB_TOKEN` is set (and `GITHUB_REPOSITORY`, or a GitHub remote named `origin`): the audit makes read-only `GET` requests for the effective rules of the default branch and for the reviews of the pull requests that changed `docs/adr/` on the audited branch. The audited branch is `--branch`, else the head branch of the workflow run, else the default branch. The rules are always those of the default branch. The `audit` workflow passes the workflow token, with `contents: read` and `pull-requests: read`. If GitHub refuses a read, the check is `n/a` and the reason says so. Classic branch protection needs an administrator token and is not read: the audit reads rulesets.
- Jira is not connected: there is none for this repository. Its checks are `n/a`, and the fix says to connect Jira, read-only.
- The ruleset file documents the setting; it is not the setting. The Indicator `k-ruleset-file` lists what the file declares, and the Verified `k-merge-gate` reads what GitHub applies. While the ruleset is not applied in the repository settings, `k-merge-gate` fails, and so do the control points it covers. The Indicator still runs and shows what the file declares.
- The sample report is generated from the working tree on top of the commit it names.

## Adding a practice or a check

1. Add the control point to a page in `../docs/`.
2. Add a check to `audit/checks.json` with the control point in `control_points`, and a runner in `audit.py` if the source is a repository file.
3. Run the tests and regenerate the sample report.
