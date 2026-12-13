"""The hand-edited emails in sample_output/my-picks: their files show the current QA result."""

import pytest

from account_research.picks import check_picks, load_picks
from account_research.research import research_all
from conftest import ROOT, SAMPLE_SNAPSHOTS

FOLDER = ROOT / "sample_output" / "my-picks"

pytestmark = pytest.mark.skipif(not (FOLDER / "picks.json").exists(), reason="no picks")


def test_pick_files_match_current_qa():
    research = {r.account.slug: r for r in research_all(SAMPLE_SNAPSHOTS)}
    for pick, md, _ in check_picks(FOLDER, research):
        assert (FOLDER / f"{pick['slug']}.md").read_text() == md, pick["slug"]


def test_picks_keep_placeholder_and_cite_real_signals():
    research = {r.account.slug: r for r in research_all(SAMPLE_SNAPSHOTS)}
    for pick in load_picks(FOLDER):
        assert "[first name]" in pick["body"]
        assert all(research[pick["slug"]].get(i) for i in pick["signal_ids"])
