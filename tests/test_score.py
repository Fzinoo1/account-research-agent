from account_research.score import render_rubric, score
from conftest import ROOT


def test_fixture_scores_with_reasons(acme):
    sc = score(acme)
    by = {x.criterion: x for x in sc.lines}
    assert by["Open roles"].points == 10 and "24" in by["Open roles"].reason
    assert by["Teams hiring"].points == 6
    assert by["Distinct locations"].points == 10
    assert by["ATS visible"].points == 5
    assert by["Growth or funding news"].points == 20
    assert "2026-10-02" in by["Growth or funding news"].reason
    assert by["Hiring recruiters"].points == 15
    assert by["Postings in last 30 days"].points == 15
    assert (sc.fit, sc.timing, sc.grade) == (31, 50, "A")
    assert all(x.reason for x in sc.lines)


def test_unknown_roles_scores_zero(acme):
    acme.signals = [s for s in acme.signals if s.kind not in (
        "open_roles", "team_count", "team", "location_count", "location", "recent_postings",
        "recruiting_roles")]
    sc = score(acme)
    assert {x.criterion: x.points for x in sc.lines}["Open roles"] == 0
    assert "unknown" in sc.lines[0].reason.lower()


def test_rubric_doc_matches_code():
    assert (ROOT / "RUBRIC.md").read_text() == render_rubric()
