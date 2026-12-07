import json
from pathlib import Path

import pytest

import audit

REPO = Path(audit.__file__).resolve().parents[3]


def write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def res(result: str, cls: str = "Verified") -> dict:
    return {"result": result, "evidence_class": cls}


# --- roll-up ----------------------------------------------------------------

@pytest.mark.parametrize(
    "results, expected",
    [
        ([res("pass"), res("fail")], "fail"),
        ([res("pass"), res("n/a")], "n/a"),
        ([res("fail"), res("n/a")], "fail"),
        ([res("pass"), res("pass", "Attested")], "pass"),
        ([res("measured", "Indicator")], "measured"),
        ([res("n/a", "Indicator")], "n/a"),
        ([res("n/a", "Indicator"), res("measured", "Indicator")], "measured"),
        ([res("pass"), res("measured", "Indicator")], "pass"),
        ([res("n/a"), res("measured", "Indicator")], "n/a"),
    ],
)
def test_roll_up_worst_wins_and_indicators_do_not_count(results, expected):
    assert audit.roll_up(results) == expected


# --- control points and validation -----------------------------------------

def test_read_control_points_parses_level_and_text_and_sorts(tmp_path):
    write(tmp_path, "pdlc/docs/build/demo.md", "\n".join([
        "# Demo",
        "- [ ] **demo-50 (COULD)** — A suggestion. → `k-a`",
        "- [ ] **demo-01 (MUST)** — A rule. → `k-a`, `k-b`",
        "- [ ] **demo-20 (SHOULD)** — An expectation.",
    ]))
    points = audit.read_control_points(tmp_path)
    assert [p["id"] for p in points] == ["demo-01", "demo-20", "demo-50"]
    assert points[0]["text"] == "A rule."
    assert points[0]["phase"] == "build"
    assert points[0]["page"] == "pdlc/docs/build/demo.md"


def test_validate_reports_unknown_unrunnable_and_uncovered():
    points = [{"id": "a-01"}, {"id": "a-02"}]
    checks = [
        {"id": "k-1", "control_points": ["a-01", "zzz-01"], "source": "repo-files", "run": "no_such_runner"},
        {"id": "k-1", "control_points": ["a-01"], "source": "jira", "run": None},
    ]
    errors = audit.validate(points, checks)
    assert "duplicate check k-1" in errors
    assert "k-1 covers unknown control point zzz-01" in errors
    assert any("no runner" in e for e in errors)
    assert "control point a-02 has no check" in errors


def test_check_on_unconnected_source_is_na(tmp_path):
    check = {"id": "k-x", "control_points": ["a-01"], "source": "jira", "evidence_class": "Verified", "run": None}
    result = audit.run_check(tmp_path, check)
    assert result["result"] == "n/a"
    assert "jira" in result["reason"]


# --- checks -----------------------------------------------------------------

def test_adr_format(tmp_path):
    good = "# ADR-0001\n\n- **Status:** Accepted\n\n## Context\n\n## Decision\n\n## Consequences\n"
    write(tmp_path, "docs/adr/0001-a.md", good)
    assert audit.adr_format(tmp_path, {"dir": "docs/adr"})[0] == "pass"
    write(tmp_path, "docs/adr/0002-b.md", "# ADR-0002\n\n## Context\n\n## Decision\n")
    result, reason, _ = audit.adr_format(tmp_path, {"dir": "docs/adr"})
    assert result == "fail"
    assert "0002-b.md: missing Status, Consequences" in reason


def test_adr_format_fails_without_adr(tmp_path):
    assert audit.adr_format(tmp_path, {"dir": "docs/adr"})[0] == "fail"


def test_adr_location(tmp_path):
    p = {"glob": "docs/adr/[0-9][0-9][0-9][0-9]-*.md"}
    assert audit.adr_location(tmp_path, p)[0] == "fail"
    write(tmp_path, "docs/adr/0001-a.md", "x")
    assert audit.adr_location(tmp_path, p)[0] == "pass"


def test_threat_model_and_rows(tmp_path):
    write(tmp_path, "tm.md", "\n".join([
        "# Threat model", "", "## Assets", "", "## Threats", "",
        "| Threat | Mitigation | Where |", "| --- | --- | --- |",
        "| A | Guard | code |", "| B |  | code |", "",
        "## Known residual risks",
    ]))
    result, values, _ = audit.threat_model(tmp_path, {"path": "tm.md", "sections": ["Assets", "Threats", "Trust boundaries"]})
    assert result == "measured"
    assert values == ["Assets: found", "Threats: found", "Trust boundaries: missing"]
    result, values, _ = audit.threat_rows(tmp_path, {"path": "tm.md", "heading": "Threats"})
    assert result == "measured"
    assert values == ["Threats in the table: 2", "Naming a mitigation or an accepted risk: 1"]


def test_indicator_is_na_when_its_file_is_missing(tmp_path):
    result, reason, _ = audit.threat_model(tmp_path, {"path": "tm.md", "sections": []})
    assert (result, reason) == ("n/a", "tm.md not found.")


def test_assistant_denies_secrets(tmp_path):
    p = {"path": ".claude/settings.json", "patterns": ["Read(./.env)", "Read(./.env.*)"]}
    write(tmp_path, p["path"], json.dumps({"permissions": {"deny": ["Read(./.env)"]}}))
    result, reason, _ = audit.assistant_denies_secrets(tmp_path, p)
    assert result == "fail" and "Read(./.env.*)" in reason
    write(tmp_path, p["path"], json.dumps({"permissions": {"deny": p["patterns"]}}))
    assert audit.assistant_denies_secrets(tmp_path, p)[0] == "pass"


def test_assistant_tests_hook(tmp_path):
    p = {"path": ".claude/settings.json", "event": "Stop", "contains": "tests"}
    settings = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "node scripts/hooks/tests-pass.mjs"}]}]}}
    write(tmp_path, p["path"], json.dumps(settings))
    assert audit.assistant_tests_hook(tmp_path, p)[1] == ["Stop hook that runs the tests: yes"]
    write(tmp_path, p["path"], json.dumps({"hooks": {}}))
    assert audit.assistant_tests_hook(tmp_path, p)[1] == ["Stop hook that runs the tests: no"]


def test_assistant_rules_file(tmp_path):
    p = {"paths": ["CLAUDE.md", "AGENTS.md"]}
    assert audit.assistant_rules_file(tmp_path, p)[0] == "fail"
    write(tmp_path, "AGENTS.md", "  \n")
    assert audit.assistant_rules_file(tmp_path, p)[0] == "fail"
    write(tmp_path, "AGENTS.md", "Rules")
    assert audit.assistant_rules_file(tmp_path, p)[0] == "pass"


def test_ruleset_file_lists_what_it_declares(tmp_path):
    p = {"path": "ruleset.json", "check": "ci"}
    ruleset = {
        "rules": [{"type": "pull_request", "parameters": {"required_approving_review_count": 0}}],
        "bypass_actors": [{"actor_id": 1}],
    }
    write(tmp_path, p["path"], json.dumps(ruleset))
    result, values, _ = audit.ruleset_file(tmp_path, p)
    assert result == "measured"
    assert values == [
        "Approving reviews required: 0",
        "Code-owner review required: no",
        "Force push blocked: no",
        "Required check ci: no",
        "Bypass actors: some or not declared",
    ]


CALLER = "on:\n  pull_request:\njobs:\n  checks:\n    uses: ./.github/workflows/node-ci.yml\n  ci:\n    if: always()\n    needs: [checks]\n    runs-on: ubuntu-latest\n"
CALLED = "on:\n  workflow_call:\njobs:\n  test:\n    runs-on: ubuntu-latest\n  build:\n    runs-on: ubuntu-latest\n"
CI_PARAMS = {"path": ".github/workflows/ci.yml", "aggregate": "ci", "test": "test"}


def test_ci_workflow_follows_a_called_workflow(tmp_path):
    write(tmp_path, ".github/workflows/ci.yml", CALLER)
    assert audit.ci_workflow(tmp_path, CI_PARAMS)[0] == "fail"  # called file missing: no test job
    write(tmp_path, ".github/workflows/node-ci.yml", CALLED)
    result, _, evidence = audit.ci_workflow(tmp_path, CI_PARAMS)
    assert result == "pass"
    assert ".github/workflows/node-ci.yml" in evidence


def test_ci_workflow_needs_an_aggregate_job_and_pull_request_trigger(tmp_path):
    write(tmp_path, ".github/workflows/node-ci.yml", CALLED)
    write(tmp_path, ".github/workflows/ci.yml", "on:\n  push:\njobs:\n  checks:\n    uses: ./.github/workflows/node-ci.yml\n")
    result, reason, _ = audit.ci_workflow(tmp_path, CI_PARAMS)
    assert result == "fail"
    assert "does not run on pull requests" in reason
    assert "no aggregate job 'ci' with needs" in reason


def test_ci_parity_lists_scripts_missing_from_package(tmp_path):
    write(tmp_path, "package.json", json.dumps({"scripts": {"test": "x"}}))
    write(tmp_path, ".github/workflows/ci.yml", "      - run: npm ci\n      - run: npm run build\n      - run: npm test\n")
    _, values, _ = audit.ci_parity(tmp_path, {"workflows": ".github/workflows/*.yml", "package": "package.json"})
    assert values == ["Scripts run by CI: build, test", "Not in package.json: build"]


def test_tests_present(tmp_path):
    write(tmp_path, "tests/a.test.ts", "")
    write(tmp_path, "tests/adversarial.json", json.dumps([1, 2, 3]))
    _, values, _ = audit.tests_present(tmp_path, {"test_glob": "tests/*.test.ts", "negative_cases": "tests/adversarial.json"})
    assert values == ["Test files: 1", "Negative cases: 3"]


def test_criteria_test_ids(tmp_path):
    write(tmp_path, "docs/features/s.md", "\n".join([
        "| ID | Criterion | Test ID |", "| --- | --- | --- |",
        "| AC-1 | One | T-1 |", "| AC-2 | Two |  |", "| R-1 | Case | R-T1 |", "| X-1 | Not counted | T |",
    ]))
    _, values, _ = audit.criteria_test_ids(tmp_path, {"glob": "docs/features/*.md"})
    assert values == ["Criteria and refusal cases: 3", "Naming a test ID: 2"]


def test_pr_template(tmp_path):
    p = {"path": ".github/pull_request_template.md", "min_items": 3}
    write(tmp_path, p["path"], "- [ ] a\n- [ ] b\n")
    assert audit.pr_template(tmp_path, p)[1] == ["Checklist items: 2 (expected at least 3)"]


RELEASE = "on:\n  workflow_dispatch:\n    inputs:\n      version:\n        required: true\njobs:\n  record:\n    needs: [test]\n    steps:\n      - run: echo > release-record.json\n"


def test_release_record(tmp_path):
    p = {"path": ".github/workflows/release.yml"}
    write(tmp_path, p["path"], RELEASE)
    assert audit.release_record(tmp_path, p)[0] == "pass"
    write(tmp_path, p["path"], "on:\n  workflow_dispatch:\njobs:\n  a:\n    steps: []\n")
    result, reason, _ = audit.release_record(tmp_path, p)
    assert result == "fail" and "does not require a version" in reason


# --- the demo itself --------------------------------------------------------

def test_demo_checks_match_practice_pages():
    points = audit.read_control_points(REPO)
    checks = json.loads((REPO / "pdlc/tooling/audit/checks.json").read_text(encoding="utf-8"))["checks"]
    assert audit.validate(points, checks) == []


def test_demo_indicator_checks_give_values_and_the_others_a_reason():
    report = audit.run(REPO, "2026-01-01")
    for check in report["checks"]:
        if check["result"] == "measured":
            assert check["evidence_class"] == "Indicator" and check["values"]
        else:
            assert check["result"] in ("pass", "fail", "n/a") and check["reason"]


def test_demo_audit_has_no_failure_and_a_result_per_control_point():
    report = audit.run(REPO, "2026-01-01")
    results = {p["id"]: p["result"] for p in report["control_points"]}
    assert len(results) == len(audit.read_control_points(REPO))
    assert "fail" not in results.values()


def test_main_writes_results_and_exits_zero(tmp_path):
    out = tmp_path / "results.json"
    assert audit.main(["--root", str(REPO), "--out", str(out), "--date", "2026-01-01"], env={}) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["run"]["date"] == "2026-01-01"


# --- GitHub source ----------------------------------------------------------

class FakeApi:
    """Answers GET paths from a dict. A missing path is a 404."""
    repo = "owner/name"

    def __init__(self, answers: dict):
        self.answers = answers

    audited_branch = "main"

    def default_branch(self) -> str:
        return "main"

    def get(self, path: str):
        if path not in self.answers:
            raise audit.ApiError(404)
        return self.answers[path]


RULES_PATH = "/repos/owner/name/rules/branches/main"
GOOD_RULES = [
    {"type": "pull_request", "parameters": {"required_approving_review_count": 1, "require_code_owner_review": True}},
    {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "ci"}]}},
]


def test_merge_gate_fails_when_no_ruleset_applies():
    result, reason, _ = audit.merge_gate(FakeApi({RULES_PATH: []}), {"check": "ci"})
    assert result == "fail"
    assert reason.startswith("No ruleset applies to main")


def test_merge_gate_passes_with_the_expected_rules():
    assert audit.merge_gate(FakeApi({RULES_PATH: GOOD_RULES}), {"check": "ci"})[0] == "pass"


def test_merge_gate_names_what_is_missing():
    rules = [{"type": "pull_request", "parameters": {"required_approving_review_count": 0}}]
    result, reason, _ = audit.merge_gate(FakeApi({RULES_PATH: rules}), {"check": "ci"})
    assert result == "fail"
    assert "no approving review is required" in reason
    assert "no code-owner review is required" in reason
    assert "the check ci is not required" in reason


COMMITS = "/repos/owner/name/commits?sha=main&path=docs/adr&per_page=30"


def test_adr_review_is_na_without_an_adr_change_on_the_branch():
    result, reason, _ = audit.adr_review(FakeApi({COMMITS: []}), {"dir": "docs/adr"})
    assert result == "n/a" and "No commit on main" in reason


def adr_api(reviews: list, pulls: list | None = None) -> FakeApi:
    pulls = [{"number": 7, "user": {"login": "alice"}}] if pulls is None else pulls
    return FakeApi({
        COMMITS: [{"sha": "abcdef123456"}],
        "/repos/owner/name/commits/abcdef123456/pulls": pulls,
        "/repos/owner/name/pulls/7/reviews?per_page=100": reviews,
    })


def test_adr_review_needs_an_approval_from_someone_else():
    own = [{"state": "APPROVED", "user": {"login": "alice"}}]
    result, reason, _ = audit.adr_review(adr_api(own), {"dir": "docs/adr"})
    assert result == "fail" and "#7 has no approving review from someone other than alice" in reason
    other = [{"state": "APPROVED", "user": {"login": "bob"}}]
    assert audit.adr_review(adr_api(other), {"dir": "docs/adr"})[0] == "pass"


def test_adr_review_fails_for_a_commit_without_a_pull_request():
    result, reason, _ = audit.adr_review(adr_api([], pulls=[]), {"dir": "docs/adr"})
    assert result == "fail" and "abcdef1 has no pull request" in reason


def test_github_check_without_a_token_is_na_and_a_refused_read_is_na(tmp_path):
    check = {"id": "k-g", "control_points": ["a-01"], "source": "github-api", "evidence_class": "Verified", "run": "merge_gate", "params": {"check": "ci"}}
    result = audit.run_check(tmp_path, check)
    assert result["result"] == "n/a" and "not connected" in result["reason"]
    refused = audit.run_check(tmp_path, check, FakeApi({}))
    assert refused["result"] == "n/a" and "HTTP 404" in refused["reason"]


def test_indicators_still_run_when_a_verified_github_check_fails(tmp_path):
    write(tmp_path, "pdlc/tooling/github/ruleset-production-merge-gate.json", json.dumps({"rules": [], "bypass_actors": []}))
    verified = {"id": "k-g", "control_points": ["a-01"], "source": "github-api", "evidence_class": "Verified", "run": "merge_gate", "params": {"check": "ci"}}
    indicator = {"id": "k-r", "control_points": ["a-01"], "source": "repo-files", "evidence_class": "Indicator", "run": "ruleset_file",
                 "params": {"path": "pdlc/tooling/github/ruleset-production-merge-gate.json", "check": "ci"}}
    results = [audit.run_check(tmp_path, c, FakeApi({RULES_PATH: []})) for c in (verified, indicator)]
    assert [r["result"] for r in results] == ["fail", "measured"]
    assert audit.roll_up(results) == "fail"


def test_adr_review_reads_the_audited_branch():
    api = FakeApi({"/repos/owner/name/commits?sha=demo/feature&path=docs/adr&per_page=30": []})
    api.audited_branch = "demo/feature"
    result, reason, _ = audit.adr_review(api, {"dir": "docs/adr"})
    assert result == "n/a" and "No commit on demo/feature" in reason


def test_audited_branch_comes_from_the_option_then_the_workflow_run(tmp_path):
    env = {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r", "GITHUB_HEAD_REF": "topic", "GITHUB_REF_NAME": "12/merge"}
    assert audit.api_from_env(tmp_path, env).audited_branch == "topic"
    assert audit.api_from_env(tmp_path, env, "chosen").audited_branch == "chosen"
    assert audit.api_from_env(tmp_path, {**env, "GITHUB_HEAD_REF": ""}).audited_branch == "12/merge"


def test_api_from_env_needs_a_token_and_a_repository(tmp_path):
    assert audit.api_from_env(tmp_path, {}) is None
    assert audit.api_from_env(tmp_path, {"GITHUB_TOKEN": "t"}) is None  # no repository and no remote
    api = audit.api_from_env(tmp_path, {"GITHUB_TOKEN": "t", "GITHUB_REPOSITORY": "o/r"})
    assert api.repo == "o/r"
