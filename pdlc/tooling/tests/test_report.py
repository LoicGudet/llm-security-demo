from pathlib import Path

import build_report


def sample_report() -> dict:
    return {
        "run": {"date": "2026-01-01", "subject": "demo", "commit": "abc1234", "sources": {"jira": "not connected", "repo-files": "connected"}},
        "checks": [
            {"check_id": "k-a", "evidence_class": "Verified", "source": "repo-files", "result": "fail", "reason": "Broken <b>.", "evidence": ["docs/a.md"]},
            {"check_id": "k-b", "evidence_class": "Verified", "source": "jira", "result": "no access", "reason": "Not connected.", "evidence": []},
            {"check_id": "k-c", "evidence_class": "Indicator", "source": "repo-files", "result": "review", "reason": "2 of 2.", "evidence": []},
        ],
        "control_points": [
            {"id": "a-01", "level": "MUST", "phase": "build", "page": "pdlc/docs/build/a.md", "text": "A rule with `code`. More text.", "result": "fail", "checks": ["k-a"]},
            {"id": "a-02", "level": "MUST", "phase": "build", "page": "pdlc/docs/build/a.md", "text": "Another rule.", "result": "no access", "checks": ["k-b"]},
            {"id": "a-50", "level": "COULD", "phase": "deploy", "page": "pdlc/docs/deploy/b.md", "text": "A hint.", "result": "review", "checks": ["k-c"]},
        ],
    }


DEFINITIONS = {
    "k-a": {"fix": "Fix A.", "limits": "Limit A."},
    "k-b": {"fix": "Connect Jira.", "limits": ""},
    "k-c": {"fix": "Fix C.", "limits": ""},
}


def build(tmp_path: Path, link_base: str | None = None) -> str:
    page = tmp_path / "pdlc" / "tooling" / "report" / "report.html"
    return build_report.build(sample_report(), DEFINITIONS, page, tmp_path, link_base)


def test_page_is_a_complete_html_document(tmp_path):
    text = build(tmp_path)
    assert text.startswith("<!doctype html>")
    assert "<title>Compliance report: demo</title>" in text
    assert text.rstrip().endswith("</html>")


def test_summary_counts_by_level_and_result(tmp_path):
    text = build(tmp_path)
    assert "<td>MUST</td><td class=num>0</td><td class=num>0</td><td class=num>1</td><td class=num>0</td><td class=num>1</td>" in text
    assert "<td>COULD</td><td class=num>0</td><td class=num>1</td>" in text


def test_summary_markdown_has_the_same_counts():
    md = build_report.summary_markdown(sample_report()["control_points"])
    assert "| MUST | 0 | 0 | 1 | 0 | 1 |" in md
    assert "| COULD | 0 | 1 | 0 | 0 | 0 |" in md


def test_rows_link_to_the_practice_page_and_give_the_first_sentence(tmp_path):
    text = build(tmp_path)
    assert 'href="../../docs/build/a.md">a-01</a>' in text
    assert "A rule with <code>code</code>." in text
    assert "More text." not in text


def test_link_base_replaces_relative_links(tmp_path):
    text = build(tmp_path, "https://example.test/repo/blob/abc/")
    assert 'href="https://example.test/repo/blob/abc/pdlc/docs/build/a.md"' in text
    assert 'href="https://example.test/repo/blob/abc/docs/a.md"' in text


def test_text_from_the_results_is_escaped(tmp_path):
    text = build(tmp_path)
    assert "Broken &lt;b&gt;." in text
    assert "Broken <b>." not in text


def test_how_to_fix_only_for_fail_and_no_access(tmp_path):
    text = build(tmp_path)
    assert "<code>k-a</code>: fail" in text and "Fix A." in text
    assert "Connect Jira." in text
    assert "Fix C." not in text


def test_audit_coverage_counts_no_access_per_source(tmp_path):
    text = build(tmp_path)
    assert "<td>jira</td><td>not connected</td><td class=num>1</td><td class=num>1</td>" in text
    assert "<td>repo-files</td><td>connected</td><td class=num>2</td><td class=num>0</td>" in text


def test_phases_without_control_points_are_left_out(tmp_path):
    text = build(tmp_path)
    assert "<h3>Build</h3>" in text and "<h3>Deploy</h3>" in text
    assert "<h3>Plan</h3>" not in text
