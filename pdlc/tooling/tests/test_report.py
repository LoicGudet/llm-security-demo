from pathlib import Path

import build_report


def sample_report() -> dict:
    return {
        "run": {"date": "2026-01-01", "subject": "demo", "commit": "abc1234", "sources": {"jira": "not connected", "repo-files": "connected"}},
        "checks": [
            {"check_id": "k-a", "evidence_class": "Verified", "source": "repo-files", "result": "fail", "reason": "Broken <b>.", "evidence": ["docs/a.md"]},
            {"check_id": "k-b", "evidence_class": "Verified", "source": "jira", "result": "n/a", "reason": "Not connected.", "evidence": []},
            {"check_id": "k-c", "evidence_class": "Indicator", "source": "repo-files", "result": "measured", "values": ["Items: 2", "Missing: none"], "evidence": []},
            {"check_id": "k-d", "evidence_class": "Indicator", "source": "repo-files", "result": "n/a", "reason": "File not found.", "evidence": []},
        ],
        "control_points": [
            {"id": "a-01", "level": "MUST", "phase": "build", "page": "pdlc/docs/build/a.md", "text": "A rule with `code`. More text.", "result": "fail", "checks": ["k-a"]},
            {"id": "a-02", "level": "MUST", "phase": "build", "page": "pdlc/docs/build/a.md", "text": "Another rule.", "result": "n/a", "checks": ["k-b"]},
            {"id": "a-50", "level": "COULD", "phase": "deploy", "page": "pdlc/docs/deploy/b.md", "text": "A hint.", "result": "measured", "checks": ["k-c"]},
            {"id": "a-51", "level": "COULD", "phase": "deploy", "page": "pdlc/docs/deploy/b.md", "text": "Another hint.", "result": "n/a", "checks": ["k-d"]},
        ],
    }


DEFINITIONS = {
    "k-a": {"condition": "A holds.", "how": "Reads <a>.", "fix": "Fix A."},
    "k-b": {"condition": "B holds.", "how": "Would read Jira.", "fix": "Connect Jira, read-only."},
    "k-c": {"condition": "C is measured.", "how": "Counts items.", "fix": "Fix C."},
    "k-d": {"condition": "D is measured.", "how": "Reads a file.", "fix": "Add the file."},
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
    assert "<td>MUST</td><td class=num>0</td><td class=num>1</td><td class=num>0</td><td class=num>1</td>" in text
    assert "<td>COULD</td><td class=num>0</td><td class=num>0</td><td class=num>1</td><td class=num>1</td>" in text


def test_summary_markdown_has_the_same_counts():
    md = build_report.summary_markdown(sample_report()["control_points"])
    assert "| Level | pass | fail | measured | n/a |" in md
    assert "| MUST | 0 | 1 | 0 | 1 |" in md
    assert "| COULD | 0 | 0 | 1 | 1 |" in md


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
    assert "Broken &lt;b&gt;." in text and "Broken <b>." not in text
    assert "Reads &lt;a&gt;." in text


def test_indicator_control_point_shows_its_values_and_n_a_when_unavailable(tmp_path):
    text = build(tmp_path)
    result_cell = text.split('<a class="cp" href="../../docs/deploy/b.md">a-50</a>')[1].split("</td>")[3]
    assert "<li>Items: 2</li><li>Missing: none</li>" in result_cell
    assert "chip" not in result_cell
    other = text.split('>a-51</a>')[1].split("</td>")[3]
    assert '<span class="chip gap">n/a</span>' in other


def test_each_control_point_has_a_button_and_a_section_with_its_checks(tmp_path):
    text = build(tmp_path)
    assert text.count('<button type="button" class="toggle"') == 4
    assert 'aria-controls="detail-a-01"' in text and 'id="detail-a-01"' in text
    section = text.split('id="detail-a-01"')[1].split("</tr>")[0]
    for label in ("Condition", "How it works", "Result", "Evidence"):
        assert f"<dt>{label}</dt>" in section
    assert "Reads &lt;a&gt;." in section


def test_how_to_fix_is_in_the_section_only_for_fail_and_n_a(tmp_path):
    text = build(tmp_path)
    assert "Fix A." in text and "Connect Jira, read-only." in text and "Add the file." in text
    assert "Fix C." not in text


def test_there_is_no_separate_checks_table_or_limits(tmp_path):
    text = build(tmp_path)
    assert "<h2>Checks</h2>" not in text
    assert "Limits" not in text


def test_audit_coverage_counts_n_a_per_source(tmp_path):
    text = build(tmp_path)
    assert "<td>jira</td><td>not connected</td><td class=num>1</td><td class=num>1</td>" in text
    assert "<td>repo-files</td><td>connected</td><td class=num>3</td><td class=num>1</td>" in text


def test_phases_without_control_points_are_left_out(tmp_path):
    text = build(tmp_path)
    assert "<h3>Build</h3>" in text and "<h3>Deploy</h3>" in text
    assert "<h3>Plan</h3>" not in text
