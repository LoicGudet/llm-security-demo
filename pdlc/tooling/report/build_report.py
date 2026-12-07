"""Report builder of the demo.

Turns the results of the audit (results.json) into one self-contained HTML page. The page
reports; it does not prove compliance. Each row states its evidence class. A Verified or
Attested control point is `pass`, `fail` or `n/a`; an Indicator one shows the values measured,
or `n/a`. The checks behind a control point are in a section that the Explain button opens.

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
RESULTS = ["pass", "fail", "measured", "n/a"]
LEVELS = ["MUST", "SHOULD", "COULD"]
CLASS_ORDER = ["Verified", "Attested", "Indicator"]
CHIP = {"pass": "pass", "fail": "fail", "measured": "info", "n/a": "gap"}

STYLE = """
:root {
  --bg: #ffffff; --fg: #1f2328; --muted: #59636e; --line: #d1d9e0; --head: #f6f8fa;
  --pass: #1a7f37; --fail: #cf222e; --info: #0550ae; --gap: #59636e;
  --pass-bg: #dafbe1; --fail-bg: #ffebe9; --info-bg: #ddf4ff; --gap-bg: #eaeef2;
  --link: #0969da;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --fg: #e6edf3; --muted: #9198a1; --line: #3d444d; --head: #151b23;
    --pass: #56d364; --fail: #ff7b72; --info: #79c0ff; --gap: #9198a1;
    --pass-bg: #12261e; --fail-bg: #2d1214; --info-bg: #102a4c; --gap-bg: #212830;
    --link: #4493f8;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 64px; }
h1 { font-size: 1.6rem; margin: 0 0 4px; }
h2 { font-size: 1.2rem; margin: 40px 0 8px; padding-top: 16px; border-top: 1px solid var(--line); }
h3 { font-size: 1rem; margin: 24px 0 8px; }
h4 { font-size: 0.95rem; margin: 0 0 6px; }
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
.chip.fail { color: var(--fail); background: var(--fail-bg); }
.chip.info { color: var(--info); background: var(--info-bg); }
.chip.gap { color: var(--gap); background: var(--gap-bg); }
.cp { font-weight: 600; }
.cp-text { display: block; color: var(--muted); font-weight: 400; margin-top: 2px; }
ul.values { margin: 0; padding-left: 18px; }
.toggle { font: inherit; font-size: 0.9em; color: var(--link); background: var(--bg); border: 1px solid var(--line); border-radius: 6px; padding: 2px 10px; cursor: pointer; }
.toggle:focus-visible { outline: 2px solid var(--link); outline-offset: 2px; }
tr.detail > td { background: var(--head); }
.check { padding: 8px 0 12px; }
.check + .check { border-top: 1px solid var(--line); padding-top: 12px; }
.tag { font-size: 0.8em; color: var(--muted); border: 1px solid var(--line); border-radius: 4px; padding: 0 6px; margin-left: 4px; font-weight: 400; }
dl { display: grid; grid-template-columns: 9rem 1fr; gap: 4px 12px; margin: 0; }
dt { color: var(--muted); }
dd { margin: 0; min-width: 0; }
@media (max-width: 640px) { main { padding: 16px; } th, td { padding: 6px 8px; } dl { grid-template-columns: 1fr; } dd { margin-bottom: 6px; } }
"""

SCRIPT = """
document.querySelectorAll('tr.detail').forEach(function (row) { row.hidden = true; });
document.querySelectorAll('button.toggle').forEach(function (button) {
  button.hidden = false;
  button.addEventListener('click', function () {
    var row = document.getElementById(button.getAttribute('aria-controls'));
    var open = row.hidden;
    row.hidden = !open;
    button.setAttribute('aria-expanded', String(open));
    button.textContent = open ? 'Hide' : 'Explain';
  });
});
"""


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def inline(text: str) -> str:
    """Escape the text, then turn `code` spans into <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(text))


def first_sentence(text: str) -> str:
    return text.split(". ")[0].rstrip(".") + "."


def chip(result: str) -> str:
    return f'<span class="chip {CHIP.get(result, "gap")}">{esc(result)}</span>'


def make_href(page: Path, root: Path, link_base: str | None):
    """Return a function that maps a repository-relative path to a link target."""
    def href(path: str) -> str:
        if link_base:
            return f"{link_base.rstrip('/')}/{path}"
        return os.path.relpath(root / path, page.parent).replace(os.sep, "/")
    return href


def table(headers: list[str], rows: list[str], numeric: set[int] = frozenset()) -> str:
    """Headers are text. Rows are `<tr>` strings, already escaped."""
    head = "".join(f'<th{" class=num" if i in numeric else ""}>{esc(h)}</th>' for i, h in enumerate(headers))
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def row(cells: list[str], numeric: set[int] = frozenset()) -> str:
    return "<tr>" + "".join(f'<td{" class=num" if i in numeric else ""}>{cell}</td>' for i, cell in enumerate(cells)) + "</tr>"


def values_list(values: list[str]) -> str:
    return '<ul class="values">' + "".join(f"<li>{inline(v)}</li>" for v in values) + "</ul>"


def summary_counts(points: list[dict]) -> list[list[int]]:
    return [[sum(1 for p in points if p["level"] == level and p["result"] == r) for r in RESULTS] for level in LEVELS]


def summary_markdown(points: list[dict]) -> str:
    lines = ["| Level | " + " | ".join(RESULTS) + " |", "| --- |" + " --- |" * len(RESULTS)]
    for level, counts in zip(LEVELS, summary_counts(points)):
        lines.append(f"| {level} | " + " | ".join(str(n) for n in counts) + " |")
    return "\n".join(lines) + "\n"


def check_result(check: dict) -> str:
    """An Indicator shows the values measured; any other result shows a chip and the reason."""
    if check["result"] == "measured":
        return values_list(check["values"])
    return chip(check["result"]) + " " + inline(check.get("reason", ""))


def check_section(check: dict, definition: dict, href) -> str:
    evidence = [f'<a href="{esc(href(e))}"><code>{esc(e)}</code></a>' for e in check["evidence"][:3]]
    if len(check["evidence"]) > 3:
        evidence.append(f"and {len(check['evidence']) - 3} more")
    items = [
        ("Condition", inline(definition["condition"])),
        ("How it works", inline(definition["how"])),
        ("Result", check_result(check)),
        ("Evidence", "<br>".join(evidence) if evidence else "—"),
    ]
    if check["result"] in ("fail", "n/a"):
        items.append(("How to fix", inline(definition["fix"])))
    rows = "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in items)
    return (
        f'<div class="check"><h4><code>{esc(check["check_id"])}</code>'
        f'<span class="tag">{esc(check["evidence_class"])}</span><span class="tag">{esc(check["source"])}</span></h4>'
        f"<dl>{rows}</dl></div>"
    )


def result_cell(point: dict, checks: dict[str, dict]) -> str:
    """Indicator-only control points show the values measured, the others a chip."""
    if point["result"] != "measured":
        return chip(point["result"])
    values = [v for c in point["checks"] for v in checks[c].get("values", [])]
    return values_list(values)


def control_point_rows(points: list[dict], checks: dict[str, dict], definitions: dict[str, dict], href) -> list[str]:
    rows = []
    for p in points:
        classes = sorted({checks[c]["evidence_class"] for c in p["checks"]}, key=CLASS_ORDER.index)
        detail_id = f"detail-{p['id']}"
        button = f'<button type="button" class="toggle" aria-expanded="false" aria-controls="{esc(detail_id)}" hidden>Explain</button>'
        rows.append(row([
            f'<a class="cp" href="{esc(href(p["page"]))}">{esc(p["id"])}</a><span class="cp-text">{inline(first_sentence(p["text"]))}</span>',
            esc(p["level"]),
            esc(", ".join(classes)),
            result_cell(p, checks),
            button,
        ]))
        sections = "".join(check_section(checks[c], definitions[c], href) for c in p["checks"])
        rows.append(f'<tr class="detail" id="{esc(detail_id)}"><td colspan="5">{sections}</td></tr>')
    return rows


def build(report: dict, definitions: dict[str, dict], page: Path, root: Path, link_base: str | None = None) -> str:
    """`page` is the path of the report page, `root` the root of the repository (relative links are computed from the page)."""
    run = report["run"]
    checks = {c["check_id"]: c for c in report["checks"]}
    points = report["control_points"]
    href = make_href(page, root, link_base)
    n = set(range(1, len(RESULTS) + 1))

    parts = [
        f"<h1>Compliance report: {esc(run['subject'])}</h1>",
        f'<p class="meta">Audit of {esc(run["date"])}, commit <code>{esc(run["commit"])}</code>'
        + (f", GitHub read on branch <code>{esc(run['branch'])}</code>" if run.get("branch") else "")
        + ". "
        "Generated by <code>pdlc/tooling/audit/audit.py</code> and <code>pdlc/tooling/report/build_report.py</code>.</p>",
        '<p class="note">The report shows where the team stands. It does not prove compliance. '
        "Verified and Attested control points are <code>pass</code>, <code>fail</code> or <code>n/a</code>. "
        "Indicator control points show the values measured, or <code>n/a</code>. "
        "The Explain button of a row shows the checks behind it.</p>",
        "<h2>Summary</h2>",
        table(["Level", *RESULTS], [row([esc(level), *[str(c) for c in counts]], n) for level, counts in zip(LEVELS, summary_counts(points))], n),
        "<h2>Control points</h2>",
    ]
    for phase in PHASES:
        rows = [p for p in points if p["phase"] == phase]
        if rows:
            parts.append(f"<h3>{esc(phase.capitalize())}</h3>")
            parts.append(table(["Control point", "Level", "Evidence class", "Result", ""], control_point_rows(rows, checks, definitions, href)))

    coverage = []
    for source, status in run["sources"].items():
        on_source = [c for c in report["checks"] if c["source"] == source]
        coverage.append(row([esc(source), esc(status), str(len(on_source)), str(sum(1 for c in on_source if c["result"] == "n/a"))], {2, 3}))
    parts += [
        "<h2>Audit coverage</h2>",
        table(["Source", "Status", "Checks", "n/a"], coverage, {2, 3}),
        '<p class="note">A check on a source that is not connected is <code>n/a</code>. This is a gap in the audit, not a finding about the team.</p>',
        "<h2>Reading the results</h2>",
        table(["Evidence class", "Results", "Meaning"], [
            row(["Verified", chip("pass") + " " + chip("fail") + " " + chip("n/a"), "Read from a system of record, or enforced by a gate."]),
            row(["Attested", chip("pass") + " " + chip("fail") + " " + chip("n/a"), "A report from an independent party, or a ticket reviewed by an independent team."]),
            row(["Indicator", chip("measured") + " " + chip("n/a"), "A heuristic. The report lists the values measured and gives no verdict: a person reads them."]),
        ]),
        table(["Result", "Meaning"], [
            row([chip("pass"), "The condition holds on the data read."]),
            row([chip("fail"), "The data was read and the condition does not hold."]),
            row([chip("measured"), "Indicator checks only: the values read, with no pass or fail."]),
            row([chip("n/a"), "Not available: the source is not connected, the data is missing, or it is outside what the sources can show. The explanation gives the reason and how to fix it."]),
        ]),
    ]
    title = f"Compliance report: {esc(run['subject'])}"
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{title}</title>\n<style>{STYLE}</style>\n</head>\n<body>\n<main>\n"
        + "\n".join(parts)
        + f"\n</main>\n<script>{SCRIPT}</script>\n</body>\n</html>\n"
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
