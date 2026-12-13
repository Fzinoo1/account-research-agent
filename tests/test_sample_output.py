"""Runs the full offline pipeline on the saved snapshots of the 20 sample accounts."""

import csv

import pytest

from account_research.pipeline import run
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


def test_committed_sample_output_matches_pipeline(results, tmp_path):
    """The committed sample_output folder is exactly what the pipeline produces."""
    out = tmp_path / "fresh"
    run(SAMPLE_SNAPSHOTS, out)
    committed = ROOT / "sample_output"
    for f in sorted(out.rglob("*")):
        if f.is_file():
            rel = f.relative_to(out)
            assert (committed / rel).read_text() == f.read_text(), rel
    with open(committed / "accounts_ranked.csv") as fh:
        assert len(list(csv.DictReader(fh))) == 20
