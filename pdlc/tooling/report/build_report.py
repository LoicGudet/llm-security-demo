"""Report builder of the demo.

Turns the results of the audit (results.json) into one self-contained HTML page. The page
reports; it does not prove compliance. Each row states its evidence class.

Usage, from the root of the repository:
    python3 pdlc/tooling/report/build_report.py results.json report.html
        [--link-base URL] [--summary summary.md]

--link-base  Prefix for the links to practice pages and evidence files, for example
             https://github.com/OWNER/REPO/blob/COMMIT. Without it, links are relative to the page.
--summary    Also write the summary table as Markdown (for a GitHub job summary, which does not
             render a full HTML page).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from pathlib import Path

PHASES = ["plan", "design", "build", "deploy"]
RESULTS = ["pass", "review", "fail", "not measurable", "no access"]
LEVELS = ["MUST", "SHOULD", "COULD"]
CLASS_ORDER = ["Verified", "Attested", "Indicator"]

STYLE = """
:root {
  --bg: #ffffff; --fg: #1f2328; --muted: #59636e; --line: #d1d9e0; --head: #f6f8fa;
  --pass: #1a7f37; --review: #9a6700; --fail: #cf222e; --gap: #59636e;
  --pass-bg: #dafbe1; --review-bg: #fff8c5; --fail-bg: #ffebe9; --gap-bg: #eaeef2;
  --link: #0969da;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --fg: #e6edf3; --muted: #9198a1; --line: #3d444d; --head: #151b23;
    --pass: #56d364; --review: #e3b341; --fail: #ff7b72; --gap: #9198a1;
    --pass-bg: #12261e; --review-bg: #272115; --fail-bg: #2d1214; --gap-bg: #212830;
    --link: #4493f8;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 64px; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.2rem; margin: 40px 0 8px; padding-top: 16px; border-top: 1px solid var(--line); }
h3 { font-size: 1rem; margin: 24px 0 8px; }
p { margin: 8px 0; }
.meta, .note { color: var(--muted); }
a { color: var(--link); }
code { font: 0.9em ui-monospace, SFMono-Regular, Menlo, monospace; background: var(--head); padding: 1px 4px; border-radius: 4px; }
.scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; }
th, td { text-align: left; vertical-align: top; padding: 8px 10px; border: 1px solid var(--line); }
th { background: var(--head); font-weight: 600; white-space: nowrap; }
td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
.chip { display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 0.85em; font-weight: 600; white-space: nowrap; }
.chip.pass { color: var(--pass); background: var(--pass-bg); }
.chip.review { color: var(--review); background: var(--review-bg); }
.chip.fail { color: var(--fail); background: var(--fail-bg); }
.chip.gap { color: var(--gap); background: var(--gap-bg); }
.cp { font-weight: 600; }
.cp-text { display: block; color: var(--muted); font-weight: 400; margin-top: 2px; }
.checks li { margin: 2px 0; }
@media (max-width: 640px) { main { padding: 16px; } th, td { padding: 6px 8px; } }
"""


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def inline(text: str) -> str:
    """Escape the text, then turn `code` spans into <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def first_sentence(text: str) -> str:
    return text.split(". ")[0].rstrip(".") + "."


def chip(result: str) -> str:
    kind = {"pass": "pass", "review": "review", "fail": "fail"}.get(result, "gap")
    return f'<span class="chip {kind}">{esc(result)}</span>'


def make_href(page: Path, root: Path, link_base: str | None):
    """Return a function that maps a repository-relative path to a link target."""
    def href(path: str) -> str:
        if link_base:
            return f"{link_base.rstrip('/')}/{path}"
        return os.path.relpath(root / path, page.parent).replace(os.sep, "/")
    return href


def table(headers: list[str], rows: list[list[str]], numeric: set[int] = frozenset()) -> str:
    """Cells are HTML that is already escaped."""
    head = "".join(f'<th{" class=num" if i in numeric else ""}>{esc(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td{" class=num" if i in numeric else ""}>{cell}</td>' for i, cell in enumerate(row)) + "</tr>"
        for row in rows
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def summary_counts(points: list[dict]) -> list[list[int]]:
    return [[sum(1 for p in points if p["level"] == level and p["result"] == r) for r in RESULTS] for level in LEVELS]


def summary_markdown(points: list[dict]) -> str:
    lines = ["| Level | " + " | ".join(RESULTS) + " |", "| --- |" + " --- |" * len(RESULTS)]
    for level, row in zip(LEVELS, summary_counts(points)):
        lines.append(f"| {level} | " + " | ".join(str(n) for n in row) + " |")
    return "\n".join(lines) + "\n"


def how_to_fix(point: dict, checks: dict[str, dict], definitions: dict[str, dict]) -> str:
    fixes = [definitions[cid]["fix"] for cid in point["checks"] if checks[cid]["result"] in ("fail", "no access")]
    return " ".join(dict.fromkeys(fixes))


def control_point_rows(points: list[dict], checks: dict[str, dict], definitions: dict[str, dict], href) -> list[list[str]]:
    rows = []
    for p in points:
        classes = sorted({checks[c]["evidence_class"] for c in p["checks"]}, key=CLASS_ORDER.index)
        names = "".join(f"<li><code>{esc(c)}</code>: {esc(checks[c]['result'])}</li>" for c in p["checks"])
        fix = how_to_fix(p, checks, definitions)
        rows.append([
            f'<a class="cp" href="{esc(href(p["page"]))}">{esc(p["id"])}</a><span class="cp-text">{inline(first_sentence(p["text"]))}</span>',
            esc(p["level"]),
            esc(", ".join(classes)),
            chip(p["result"]),
            f'<ul class="checks">{names}</ul>',
            inline(fix) if fix else "—",
        ])
    return rows


def build(report: dict, definitions: dict[str, dict], page: Path, root: Path, link_base: str | None = None) -> str:
    """`page` is the path of the report page, `root` the root of the repository (relative links are computed from the page)."""
    run = report["run"]
    checks = {c["check_id"]: c for c in report["checks"]}
    points = report["control_points"]
    href = make_href(page, root, link_base)

    parts = [
        f"<h1>Compliance report: {esc(run['subject'])}</h1>",
        f'<p class="meta">Audit of {esc(run["date"])}, commit <code>{esc(run["commit"])}</code>. '
        "Generated by <code>pdlc/tooling/audit/audit.py</code> and <code>pdlc/tooling/report/build_report.py</code>.</p>",
        '<p class="note">The report shows where the team stands. It does not prove compliance: each row states the evidence class, '
        "and an Indicator is a value to read, not a verdict.</p>",
        "<h2>Summary</h2>",
        table(["Level", *RESULTS], [[esc(level), *[str(n) for n in row]] for level, row in zip(LEVELS, summary_counts(points))], numeric=set(range(1, len(RESULTS) + 1))),
        "<h2>Control points</h2>",
    ]
    for phase in PHASES:
        rows = [p for p in points if p["phase"] == phase]
        if rows:
            parts.append(f"<h3>{esc(phase.capitalize())}</h3>")
            parts.append(table(["Control point", "Level", "Evidence class", "Result", "Checks", "How to fix"], control_point_rows(rows, checks, definitions, href)))

    check_rows = []
    for c in report["checks"]:
        shown = [f'<a href="{esc(href(e))}"><code>{esc(e)}</code></a>' for e in c["evidence"][:3]]
        if len(c["evidence"]) > 3:
            shown.append(f"and {len(c['evidence']) - 3} more")
        limits = definitions[c["check_id"]]["limits"]
        check_rows.append([
            f"<code>{esc(c['check_id'])}</code>", esc(c["evidence_class"]), esc(c["source"]), chip(c["result"]),
            inline(c["reason"]), inline(limits) if limits else "—", "<br>".join(shown) if shown else "—",
        ])
    parts += ["<h2>Checks</h2>", table(["Check", "Class", "Source", "Result", "Reason", "Limits", "Evidence"], check_rows)]

    coverage = []
    for source, status in run["sources"].items():
        on_source = [c for c in report["checks"] if c["source"] == source]
        coverage.append([esc(source), esc(status), str(len(on_source)), str(sum(1 for c in on_source if c["result"] == "no access"))])
    parts += [
        "<h2>Audit coverage</h2>",
        table(["Source", "Status", "Checks", "No access"], coverage, numeric={2, 3}),
        '<p class="note">A check on a source that is not connected returns <code>no access</code>. This is a gap in the audit, not a finding about the team.</p>',
        "<h2>Reading the results</h2>",
        table(["Result", "Meaning"], [
            [chip("pass"), "The condition holds on the data read."],
            [chip("fail"), "The data was read and the condition does not hold."],
            [chip("review"), "Indicator checks only: a value to read, with no pass or fail."],
            [chip("not measurable"), "Outside what the sources can show."],
            [chip("no access"), "The source is not connected, or refused the read."],
        ]),
        table(["Evidence class", "Meaning"], [
            ["Verified", "Read from a system of record, or enforced by a gate."],
            ["Attested", "A report from an independent party, or a ticket reviewed by an independent team."],
            ["Indicator", "A heuristic. It gives a level of confidence, not proof."],
        ]),
    ]
    title = f"Compliance report: {esc(run['subject'])}"
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n"
        + "\n".join(parts)
        + "\n</main>\n</body>\n</html>\n"
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Build the HTML compliance report from the audit results.")
    parser.add_argument("results", type=Path)
    parser.add_argument("page", type=Path)
    parser.add_argument("--link-base", default=None)
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args(argv[1:])
    page = args.page.resolve()
    root = Path(__file__).resolve().parents[3]
    report = json.loads(args.results.read_text(encoding="utf-8"))
    checks = json.loads((root / "pdlc" / "tooling" / "audit" / "checks.json").read_text(encoding="utf-8"))["checks"]
    definitions = {c["id"]: c for c in checks}
    page.write_text(build(report, definitions, page, root, args.link_base), encoding="utf-8")
    print(f"Wrote {page}")
    if args.summary:
        args.summary.write_text(summary_markdown(report["control_points"]), encoding="utf-8")
        print(f"Wrote {args.summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
