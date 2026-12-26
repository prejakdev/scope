import json

from scope.models import Outcome, Result
from scope.reports.export import Report, render_html, render_json, render_txt, write_report
from scope.storage.history import Investigation

CASE = Investigation(7, "prejak", "2026-12-25T05:00:00+00:00", False, 2, 3)
RESULTS = [
    Result("a", "<script>x</script>", "prejak", Outcome.FOUND, "javascript:alert(1)"),
    Result(
        "b", "GitHub", "prejak", Outcome.FOUND, 'https://github.com/prejak?a="1"',
        category="development",
    ),
    Result("c", "GitLab", "prejak", Outcome.NOT_FOUND),
]
REPORT = Report(CASE, RESULTS)


def test_html_escapes_content_and_blocks_unsafe_links():
    html = render_html(REPORT)
    assert "<script>" not in html
    assert 'href="javascript' not in html
    assert 'href="https://github.com/prejak?a=&quot;1&quot;"' in html


def test_text_and_json_carry_the_same_facts():
    text = render_txt(REPORT)
    assert "Profiles found    2" in text and "DEVELOPMENT" in text and "GitLab" not in text
    document = json.loads(render_json(REPORT))
    assert len(document["results"]) == 3
    assert document["investigation"]["username"] == "prejak"


def test_report_is_written_with_a_safe_name(tmp_path):
    path = write_report(REPORT, "txt", tmp_path)
    assert path.name == "scope-prejak-7.txt" and path.exists()
