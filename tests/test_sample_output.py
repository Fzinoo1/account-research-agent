"""Runs the full offline pipeline on the saved snapshots of the 20 sample accounts."""

import csv
import json

import pytest

from account_research import qa
from account_research.models import Draft
from account_research.pipeline import render_messages, run
from account_research.research import research_all
from conftest import ROOT, SAMPLE_SNAPSHOTS

pytestmark = pytest.mark.skipif(not any(SAMPLE_SNAPSHOTS.glob("*/index.json")),
                                reason="no sample snapshots")


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    return run(SAMPLE_SNAPSHOTS, tmp_path_factory.mktemp("out"))


def test_twenty_accounts(results):
    assert len(results) == 20


def test_every_written_draft_passes_qa(results):
    for res, _, checked, _ in results:
        for d, r in checked:
            assert r.passed, (res.account.name, d.variant, r.failures, d.body)


def test_every_account_with_signals_gets_four_drafts(results):
    for res, _, checked, _ in results:
        if res.signals:
            assert len(checked) == 4, res.account.name


def test_ranked_and_graded(results):
    totals = [sc.total for _, sc, _, _ in results]
    assert totals == sorted(totals, reverse=True)
    assert all(sc.grade in "ABC" for _, sc, _, _ in results)


COMMITTED = ROOT / "sample_output"


def test_committed_sample_output_matches_pipeline(results, tmp_path):
    """Briefs, ranking, research and the template drafts are exactly what the offline
    pipeline produces. The template drafts are committed under messages_template/."""
    out = tmp_path / "fresh"
    run(SAMPLE_SNAPSHOTS, out)
    for f in sorted(out.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(out)
        if rel.parts[0] == "messages":
            assert (COMMITTED / "messages_template" / rel.name).read_text() == f.read_text(), rel
        elif rel.name not in ("qa_report.json", "drafts.json"):
            assert (COMMITTED / rel).read_text() == f.read_text(), rel
    with open(COMMITTED / "accounts_ranked.csv") as fh:
        assert len(list(csv.DictReader(fh))) == 20


def test_committed_claude_drafts_pass_qa_offline():
    """The Claude drafts were made once with a live API call. Re-check every one against
    research rebuilt from the snapshots, and check the Markdown files show exactly them."""
    saved = {a["slug"]: a for a in json.loads((COMMITTED / "drafts.json").read_text())}
    by_slug = {r.account.slug: r for r in research_all(SAMPLE_SNAPSHOTS)}
    assert set(saved) == set(by_slug)
    for slug, entry in saved.items():
        res = by_slug[slug]
        drafts = [Draft(**d) for d in entry["drafts"]]
        checked = [(d, qa.check(d, res)) for d in drafts]
        for d, r in checked:
            assert r.passed, (slug, d.variant, d.writer, r.failures)
        md = (COMMITTED / "messages" / f"{slug}.md").read_text()
        assert md == render_messages(res, checked, entry["log"]), slug
