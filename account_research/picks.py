"""Hand-edited emails kept beside the generated drafts they replace, with their QA result.

The person's text is stored verbatim in sample_output/my-picks/picks.json and is never
changed here. This module only renders each pick next to its generated draft and runs the
same quality check on it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Tuple

from . import qa
from .models import Draft, QAResult, Research


def load_picks(folder: Path) -> List[dict]:
    return json.loads((folder / "picks.json").read_text())


def pick_draft(pick: dict) -> Draft:
    return Draft(channel="email", variant=pick["replaces"], subject=pick["subject"],
                 body=pick["body"], signal_ids=list(pick["signal_ids"]), writer="person")


def generated_draft(drafts_json: Path, slug: str, variant: str) -> Draft:
    entry = next(a for a in json.loads(drafts_json.read_text()) if a["slug"] == slug)
    d = next(x for x in entry["drafts"] if x["channel"] == "email" and x["variant"] == variant)
    return Draft(**d)


def _status(r: QAResult) -> str:
    return "PASS" if r.passed else "FAIL: " + "; ".join(r.failures)


def render_pick(pick: dict, gen: Draft, gen_qa: QAResult, mine_qa: QAResult) -> str:
    return "\n".join([
        f"# {pick['company']}: my pick", "",
        f"Replaces generated Email {pick['replaces']}.", "",
        f"**What I changed and why:** {pick['note']}", "",
        "## My version", "",
        f"_QA: {_status(mine_qa)} | {mine_qa.word_count} words | signals: "
        f"{', '.join(pick['signal_ids'])}_", "",
        "```text", f"Subject: {pick['subject']}", "", pick["body"], "```", "",
        f"## Generated Email {gen.variant}", "",
        f"_QA: {_status(gen_qa)} | {gen_qa.word_count} words | signals: "
        f"{', '.join(gen.signal_ids)} | writer: {gen.writer}_", "",
        "```text", f"Subject: {gen.subject}", "", gen.body, "```", "",
    ])


def check_picks(folder: Path, research: dict) -> List[Tuple[dict, str, QAResult]]:
    """Return (pick, rendered Markdown, QA result of the person's version) for each pick."""
    out = []
    for pick in load_picks(folder):
        res: Research = research[pick["slug"]]
        gen = generated_draft(folder.parent / "drafts.json", pick["slug"], pick["replaces"])
        mine = pick_draft(pick)
        mine_qa = qa.check(mine, res)
        out.append((pick, render_pick(pick, gen, qa.check(gen, res), mine_qa), mine_qa))
    return out
