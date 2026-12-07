"""Audit runner of the demo.

Reads the control points from the practice pages in pdlc/docs, runs the checks of
checks.json, and writes one result per check and per control point.

A check reads one source. `repo-files` is always connected. `github-api` is connected when
the environment has GITHUB_TOKEN (and GITHUB_REPOSITORY, or a GitHub remote named origin):
the audit then makes read-only requests. A check on a source that is not connected, or that
GitHub refuses, returns `n/a`: a gap in the audit, not a finding about the team.

Results: Verified and Attested checks give `pass`, `fail` or `n/a`. Indicator checks give the
list of values measured (`measured`) or `n/a`.

Usage, from the root of the repository:
    python3 pdlc/tooling/audit/audit.py [--out results.json] [--date YYYY-MM-DD]
    GITHUB_TOKEN=$(gh auth token) python3 pdlc/tooling/audit/audit.py [--branch NAME]   # with GitHub connected

Exit code: 0 when no control point fails, 1 when one fails, 2 when the checks and the
practice pages do not match.
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PHASES = ["plan", "design", "build", "deploy"]
LEVELS = ["MUST", "SHOULD", "COULD"]
VERIFIED_CLASSES = {"Verified", "Attested"}
CONTROL_POINT = re.compile(r"^- \[[ x]\] \*\*([a-z0-9-]+) \((MUST|SHOULD|COULD)\)\*\* — (.*)$")


# --- reading helpers --------------------------------------------------------

def read_text(root: Path, rel: str) -> str | None:
    path = root / rel
    return path.read_text(encoding="utf-8") if path.is_file() else None


def read_json(root: Path, rel: str) -> dict | None:
    text = read_text(root, rel)
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def files(root: Path, pattern: str) -> list[Path]:
    return sorted(Path(p) for p in glob.glob(str(root / pattern)) if Path(p).is_file())


def job_blocks(text: str) -> dict[str, str]:
    """Job id -> text of the job, for a GitHub Actions workflow (line based, no YAML parser)."""
    start = re.search(r"(?m)^jobs:\s*$", text)
    if not start:
        return {}
    blocks: dict[str, list[str]] = {}
    current = None
    for line in text[start.end():].splitlines():
        if re.match(r"^\S", line):
            break
        job = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if job:
            current = job.group(1)
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return {k: "\n".join(v) for k, v in blocks.items()}


def table_rows(text: str, heading: str) -> list[list[str]]:
    """Rows of the first table under `## heading`, without the header and separator."""
    match = re.search(rf"(?m)^## {re.escape(heading)}\s*$", text)
    if not match:
        return []
    rows: list[list[str]] = []
    for line in text[match.end():].splitlines():
        if line.startswith("## "):
            break
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
    return rows[2:]


# --- checks: (root, params) -> (result, reason, evidence) -------------------

def adr_format(root: Path, p: dict):
    adrs = files(root, p["dir"] + "/*.md")
    if not adrs:
        return "fail", f"No ADR in {p['dir']}/.", []
    bad = []
    for adr in adrs:
        text = adr.read_text(encoding="utf-8")
        missing = [h for h in ("Context", "Decision", "Consequences") if not re.search(rf"(?m)^## {h}\b", text)]
        if not re.search(r"(?mi)^\W*status\W", text):
            missing.insert(0, "Status")
        if missing:
            bad.append(f"{adr.name}: missing {', '.join(missing)}")
    evidence = [str(a.relative_to(root)) for a in adrs]
    if bad:
        return "fail", "; ".join(bad) + ".", evidence
    return "pass", f"{len(adrs)} ADRs have Status, Context, Decision and Consequences.", evidence


def adr_location(root: Path, p: dict):
    found = files(root, p["glob"])
    evidence = [str(f.relative_to(root)) for f in found]
    if found:
        return "pass", f"{len(found)} numbered ADRs found.", evidence
    return "fail", "No numbered ADR found.", []


def threat_model(root: Path, p: dict):
    text = read_text(root, p["path"])
    if text is None:
        return "n/a", f"{p['path']} not found.", []
    values = []
    for section in p["sections"]:
        found = re.search(rf"(?m)^## {re.escape(section)}\s*$", text)
        values.append(f"{section}: {'found' if found else 'missing'}")
    return "measured", values, [p["path"]]


def threat_rows(root: Path, p: dict):
    text = read_text(root, p["path"])
    if text is None:
        return "n/a", f"{p['path']} not found.", []
    rows = table_rows(text, p["heading"])
    named = [r for r in rows if len(r) > 1 and r[1]]
    values = [f"Threats in the table: {len(rows)}", f"Naming a mitigation or an accepted risk: {len(named)}"]
    return "measured", values, [p["path"]]


def assistant_denies_secrets(root: Path, p: dict):
    settings = read_json(root, p["path"])
    if settings is None:
        return "fail", f"{p['path']} not found or not valid JSON.", []
    deny = settings.get("permissions", {}).get("deny", [])
    missing = [x for x in p["patterns"] if x not in deny]
    if missing:
        return "fail", f"Not denied: {', '.join(missing)}.", [p["path"]]
    return "pass", f"{' and '.join(p['patterns'])} are in permissions.deny.", [p["path"]]


def assistant_tests_hook(root: Path, p: dict):
    settings = read_json(root, p["path"])
    if settings is None:
        return "n/a", f"{p['path']} not found or not valid JSON.", []
    commands = [
        h.get("command", "")
        for group in settings.get("hooks", {}).get(p["event"], [])
        for h in group.get("hooks", [])
    ]
    hit = any(p["contains"] in c for c in commands)
    return "measured", [f"{p['event']} hook that runs the tests: {'yes' if hit else 'no'}"], [p["path"]]


def assistant_rules_file(root: Path, p: dict):
    for rel in p["paths"]:
        text = read_text(root, rel)
        if text and text.strip():
            return "pass", f"{rel} exists.", [rel]
    return "fail", f"None of {', '.join(p['paths'])} exists or has content.", []


def ruleset_file(root: Path, p: dict):
    ruleset = read_json(root, p["path"])
    if ruleset is None:
        return "n/a", f"{p['path']} not found or not valid JSON.", []
    rules = {r.get("type"): r.get("parameters", {}) for r in ruleset.get("rules", [])}
    pull = rules.get("pull_request", {})
    contexts = [c.get("context") for c in rules.get("required_status_checks", {}).get("required_status_checks", [])]
    yes_no = lambda flag: "yes" if flag else "no"
    values = [
        f"Approving reviews required: {pull.get('required_approving_review_count', 0)}",
        f"Code-owner review required: {yes_no(pull.get('require_code_owner_review'))}",
        f"Force push blocked: {yes_no('non_fast_forward' in rules)}",
        f"Required check {p['check']}: {yes_no(p['check'] in contexts)}",
        f"Bypass actors: {'none' if ruleset.get('bypass_actors') == [] else 'some or not declared'}",
    ]
    return "measured", values, [p["path"]]


def ci_workflow(root: Path, p: dict):
    text = read_text(root, p["path"])
    if text is None:
        return "fail", f"{p['path']} not found.", []
    evidence = [p["path"]]
    job_ids = set(job_blocks(text))
    for ref in re.findall(r"uses:\s*\./(\.github/workflows/[\w.-]+)", text):
        called = read_text(root, ref)
        if called:
            job_ids |= set(job_blocks(called))
            evidence.append(ref)
    problems = []
    if not re.search(r"(?m)^\s*pull_request\b", text):
        problems.append("does not run on pull requests")
    aggregate = job_blocks(text).get(p["aggregate"])
    if aggregate is None or "needs:" not in aggregate:
        problems.append(f"has no aggregate job '{p['aggregate']}' with needs")
    if not any(p["test"] in job for job in job_ids):
        problems.append("has no test job")
    if problems:
        return "fail", "The workflow " + ", and ".join(problems) + ".", evidence
    return "pass", "Runs on pull requests, has a test job and an aggregate job.", evidence


def ci_parity(root: Path, p: dict):
    package = read_json(root, p["package"])
    if package is None:
        return "n/a", f"{p['package']} not found or not valid JSON.", []
    scripts = set(package.get("scripts", {}))
    used: set[str] = set()
    evidence = [p["package"]]
    for wf in files(root, p["workflows"]):
        evidence.append(str(wf.relative_to(root)))
        for line in wf.read_text(encoding="utf-8").splitlines():
            m = re.search(r"run:\s*npm\s+(?:run\s+)?([\w:-]+)", line)
            if m and m.group(1) not in {"ci", "install", "i"}:
                used.add(m.group(1))
    missing = sorted(used - scripts)
    values = [f"Scripts run by CI: {', '.join(sorted(used)) or 'none'}", f"Not in {p['package']}: {', '.join(missing) or 'none'}"]
    return "measured", values, evidence


def tests_present(root: Path, p: dict):
    tests = files(root, p["test_glob"])
    negative = read_text(root, p["negative_cases"])
    cases = None
    if negative is not None:
        try:
            cases = len(json.loads(negative))
        except (json.JSONDecodeError, TypeError):
            cases = None
    values = [f"Test files: {len(tests)}"]
    values.append(f"Negative cases: {cases}" if cases is not None else f"Negative cases: no list at {p['negative_cases']}")
    evidence = [str(t.relative_to(root)) for t in tests] + ([p["negative_cases"]] if negative is not None else [])
    return "measured", values, evidence


def criteria_test_ids(root: Path, p: dict):
    total = named = 0
    evidence = []
    for story in files(root, p["glob"]):
        evidence.append(str(story.relative_to(root)))
        for line in story.read_text(encoding="utf-8").splitlines():
            if re.match(r"^\|\s*(AC|R)-\d+\s*\|", line):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                total += 1
                if cells[-1] and cells[-1] != "—":
                    named += 1
    return "measured", [f"Criteria and refusal cases: {total}", f"Naming a test ID: {named}"], evidence


def pr_template(root: Path, p: dict):
    text = read_text(root, p["path"])
    if text is None:
        return "n/a", f"{p['path']} not found.", []
    items = len(re.findall(r"(?m)^- \[ \]", text))
    return "measured", [f"Checklist items: {items} (expected at least {p['min_items']})"], [p["path"]]


def release_record(root: Path, p: dict):
    text = read_text(root, p["path"])
    if text is None:
        return "fail", f"{p['path']} not found.", []
    problems = []
    if not re.search(r"(?s)inputs:\s+version:.*?required:\s*true", text):
        problems.append("does not require a version")
    if "release-record" not in text:
        problems.append("writes no release record")
    if "needs" not in text:
        problems.append("does not record the results of other jobs")
    if problems:
        return "fail", "The workflow " + ", and ".join(problems) + ".", [p["path"]]
    return "pass", "The workflow requires a version and writes a release record with the check results.", [p["path"]]


RUNNERS = {
    fn.__name__: fn
    for fn in (
        adr_format, adr_location, threat_model, threat_rows, assistant_denies_secrets,
        assistant_tests_hook, assistant_rules_file, ruleset_file, ci_workflow, ci_parity,
        tests_present, criteria_test_ids, pr_template, release_record,
    )
}


# --- GitHub: read-only requests ---------------------------------------------

class ApiError(Exception):
    """GitHub refused the read or could not answer. `status` is 0 when there was no answer."""

    def __init__(self, status: int):
        super().__init__(f"HTTP {status}" if status else "no answer")
        self.status = status


class GitHubApi:
    """Read-only client. Only GET requests are made."""

    def __init__(self, token: str, repo: str, branch: str | None = None, base: str = "https://api.github.com"):
        self.token, self.repo, self.branch, self.base = token, repo, branch, base
        self._default_branch: str | None = None

    def get(self, path: str):
        request = urllib.request.Request(
            self.base + path,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "compliance-audit",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return json.load(response)
        except urllib.error.HTTPError as err:
            raise ApiError(err.code) from err
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as err:
            raise ApiError(0) from err

    def default_branch(self) -> str:
        if self._default_branch is None:
            self._default_branch = self.get(f"/repos/{self.repo}")["default_branch"]
        return self._default_branch


    @property
    def audited_branch(self) -> str:
        """The branch whose history is audited: the one asked for, else the default branch."""
        return self.branch or self.default_branch()


def repo_from_remote(root: Path) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?$", out.stdout.strip())
    return m.group(1) if m else None


def api_from_env(root: Path, env: dict, branch: str | None = None) -> GitHubApi | None:
    """`branch` defaults to the branch of the workflow run (the head of a pull request, else the pushed branch)."""
    token = env.get("GITHUB_TOKEN")
    repo = env.get("GITHUB_REPOSITORY") or repo_from_remote(root)
    branch = branch or env.get("GITHUB_HEAD_REF") or env.get("GITHUB_REF_NAME") or None
    return GitHubApi(token, repo, branch) if token and repo else None


def merge_gate(api, p: dict):
    branch = api.default_branch()
    rules = api.get(f"/repos/{api.repo}/rules/branches/{branch}")
    if not rules:
        return "fail", (
            f"No ruleset applies to {branch}: no pull request, approving review, code-owner review "
            f"or required check {p['check']} is enforced."
        ), []
    pulls = [r.get("parameters") or {} for r in rules if r.get("type") == "pull_request"]
    contexts = {
        c.get("context")
        for r in rules if r.get("type") == "required_status_checks"
        for c in (r.get("parameters") or {}).get("required_status_checks", [])
    }
    problems = []
    if not pulls:
        problems.append("no pull request is required")
    else:
        if max(x.get("required_approving_review_count", 0) for x in pulls) < 1:
            problems.append("no approving review is required")
        if not any(x.get("require_code_owner_review") for x in pulls):
            problems.append("no code-owner review is required")
    if p["check"] not in contexts:
        problems.append(f"the check {p['check']} is not required")
    if problems:
        return "fail", f"On {branch}: " + ", and ".join(problems) + ".", []
    return "pass", f"On {branch}: a pull request with an approving review and code-owner review, and the required check {p['check']}.", []


def adr_review(api, p: dict):
    branch = api.audited_branch
    commits = api.get(f"/repos/{api.repo}/commits?sha={quote(branch, safe='/')}&path={p['dir']}&per_page=30")
    if not commits:
        return "n/a", f"No commit on {branch} has changed {p['dir']}/ yet, so there is no review to read.", []
    problems, reviewed = [], set()
    for commit_ in commits:
        pulls = api.get(f"/repos/{api.repo}/commits/{commit_['sha']}/pulls")
        if not pulls:
            problems.append(f"{commit_['sha'][:7]} has no pull request")
        for pull in pulls:
            if pull["number"] in reviewed:
                continue
            reviewed.add(pull["number"])
            author = pull["user"]["login"]
            reviews = api.get(f"/repos/{api.repo}/pulls/{pull['number']}/reviews?per_page=100")
            if not any(r.get("state") == "APPROVED" and r["user"]["login"] != author for r in reviews):
                problems.append(f"#{pull['number']} has no approving review from someone other than {author}")
    if problems:
        return "fail", "; ".join(problems) + ".", []
    return "pass", f"{len(reviewed)} pull request(s) that changed {p['dir']}/ have an approving review from someone other than the author.", []


GITHUB_RUNNERS = {fn.__name__: fn for fn in (merge_gate, adr_review)}
IMPLEMENTED = {"repo-files": RUNNERS, "github-api": GITHUB_RUNNERS}


# --- control points, checks and roll-up -------------------------------------

def read_control_points(root: Path) -> list[dict]:
    points = []
    for phase in PHASES:
        for page in sorted((root / "pdlc" / "docs" / phase).glob("*.md")):
            for line in page.read_text(encoding="utf-8").splitlines():
                m = CONTROL_POINT.match(line)
                if m:
                    points.append({
                        "id": m.group(1),
                        "level": m.group(2),
                        "phase": phase,
                        "page": str(page.relative_to(root)),
                        "text": m.group(3).split(" → ")[0].strip(),
                    })
    return sorted(points, key=lambda c: (PHASES.index(c["phase"]), LEVELS.index(c["level"]), c["id"]))


def validate(points: list[dict], checks: list[dict]) -> list[str]:
    errors = []
    ids = [c["id"] for c in checks]
    errors += [f"duplicate check {i}" for i in sorted({i for i in ids if ids.count(i) > 1})]
    known = {p["id"] for p in points}
    covered: set[str] = set()
    for c in checks:
        for cp in c["control_points"]:
            covered.add(cp)
            if cp not in known:
                errors.append(f"{c['id']} covers unknown control point {cp}")
        if c["source"] in IMPLEMENTED and c.get("run") not in IMPLEMENTED[c["source"]]:
            errors.append(f"{c['id']} has no runner for the source {c['source']}")
    errors += [f"control point {cp} has no check" for cp in sorted(known - covered)]
    return errors


def run_check(root: Path, check: dict, api=None) -> dict:
    result = {
        "check_id": check["id"],
        "control_points": check["control_points"],
        "source": check["source"],
        "evidence_class": check["evidence_class"],
    }
    source = check["source"]
    if source == "repo-files":
        call = lambda: RUNNERS[check["run"]](root, check.get("params", {}))
    elif source == "github-api" and api is not None:
        call = lambda: GITHUB_RUNNERS[check["run"]](api, check.get("params", {}))
    else:
        result.update(result="n/a", reason=f"The source {source} is not connected.", evidence=[])
        return result
    try:
        outcome, detail, evidence = call()
    except ApiError as err:
        result.update(result="n/a", reason=f"GitHub did not answer the read ({err}). The token may lack the read permission.", evidence=[])
        return result
    if outcome == "measured":
        result.update(result=outcome, values=detail, evidence=evidence)
    else:
        result.update(result=outcome, reason=detail, evidence=evidence)
    return result


def roll_up(results: list[dict]) -> str:
    """Verified and Attested checks give pass, fail or n/a, and the worst wins. Indicator checks do not
    enter the roll-up: a control point that has only Indicators is `measured`, or `n/a` if none could be read."""
    verified = [r["result"] for r in results if r["evidence_class"] in VERIFIED_CLASSES]
    for value in ("fail", "n/a"):
        if value in verified:
            return value
    if verified:
        return "pass"
    return "measured" if any(r["result"] == "measured" for r in results) else "n/a"


def run(root: Path, date: str | None = None, api=None) -> dict:
    points = read_control_points(root)
    checks = json.loads((HERE / "checks.json").read_text(encoding="utf-8"))["checks"]
    errors = validate(points, checks)
    if errors:
        raise ValueError("; ".join(errors))
    results = [run_check(root, c, api) for c in checks]
    by_id = {r["check_id"]: r for r in results}
    rolled = []
    for p in points:
        supporting = [c["id"] for c in checks if p["id"] in c["control_points"]]
        rolled.append({**p, "result": roll_up([by_id[i] for i in supporting]), "checks": supporting})
    return {
        "run": {
            "date": date or datetime.date.today().isoformat(),
            "subject": root.name,
            "commit": commit(root),
            **({"branch": api.audited_branch} if api is not None else {}),
            "sources": {s: ("connected" if connected(s, api) else "not connected") for s in sorted({c["source"] for c in checks})},
        },
        "checks": results,
        "control_points": rolled,
    }


def connected(source: str, api) -> bool:
    return source == "repo-files" or (source == "github-api" and api is not None)


def commit(root: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: list[str] | None = None, env: dict | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=Path("results.json"))
    parser.add_argument("--date")
    parser.add_argument("--branch", help="Branch whose history the GitHub checks read (default: the branch of the workflow run, else the default branch).")
    args = parser.parse_args(argv)
    try:
        root = args.root.resolve()
        report = run(root, args.date, api_from_env(root, os.environ if env is None else env, args.branch))
    except ValueError as err:
        print(f"Checks and practice pages do not match: {err}", file=sys.stderr)
        return 2
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    counts: dict[str, int] = {}
    for cp in report["control_points"]:
        counts[cp["result"]] = counts.get(cp["result"], 0) + 1
    print(f"{len(report['control_points'])} control points: " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())))
    return 1 if counts.get("fail") else 0


if __name__ == "__main__":
    sys.exit(main())
