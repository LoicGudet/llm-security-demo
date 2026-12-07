"""Audit runner of the demo.

Reads the control points from the practice pages in pdlc/docs, runs the checks of
checks.json, and writes one result per check and per control point.

A check reads one source. Only `repo-files` is connected in this demo. A check on a
source that is not connected returns `n/a`: a gap in the audit, not a finding about the
team.

Results: Verified and Attested checks give `pass`, `fail` or `n/a`. Indicator checks give the
list of values measured (`measured`) or `n/a`.

Usage, from the root of the repository:
    python3 pdlc/tooling/audit/audit.py [--out results.json] [--date YYYY-MM-DD]

Exit code: 0 when no control point fails, 1 when one fails, 2 when the checks and the
practice pages do not match.
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
PHASES = ["plan", "design", "build", "deploy"]
LEVELS = ["MUST", "SHOULD", "COULD"]
CONNECTED = {"repo-files"}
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
        if c["source"] in CONNECTED and c.get("run") not in RUNNERS:
            errors.append(f"{c['id']} has no runner for the connected source {c['source']}")
    errors += [f"control point {cp} has no check" for cp in sorted(known - covered)]
    return errors


def run_check(root: Path, check: dict) -> dict:
    result = {
        "check_id": check["id"],
        "control_points": check["control_points"],
        "source": check["source"],
        "evidence_class": check["evidence_class"],
    }
    if check["source"] not in CONNECTED:
        result.update(result="n/a", reason=f"The source {check['source']} is not connected in this demo.", evidence=[])
        return result
    outcome, detail, evidence = RUNNERS[check["run"]](root, check.get("params", {}))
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


def run(root: Path, date: str | None = None) -> dict:
    points = read_control_points(root)
    checks = json.loads((HERE / "checks.json").read_text(encoding="utf-8"))["checks"]
    errors = validate(points, checks)
    if errors:
        raise ValueError("; ".join(errors))
    results = [run_check(root, c) for c in checks]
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
            "sources": {s: ("connected" if s in CONNECTED else "not connected") for s in sorted({c["source"] for c in checks})},
        },
        "checks": results,
        "control_points": rolled,
    }


def commit(root: Path) -> str:
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=Path("results.json"))
    parser.add_argument("--date")
    args = parser.parse_args(argv)
    try:
        report = run(args.root.resolve(), args.date)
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
