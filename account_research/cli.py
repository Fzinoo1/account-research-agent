"""Command line entry point. Nothing here sends email or posts anywhere."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import pipeline
from .models import Account
from .score import render_rubric


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="account_research",
                                description="Draft account briefs and first-touch messages "
                                            "from public company pages.")
    sub = p.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fetch", help="(online) save snapshots of public pages")
    f.add_argument("--accounts", type=Path, default=Path("accounts.csv"))
    f.add_argument("--snapshots", type=Path, default=Path("snapshots"))
    f.add_argument("--only", help="fetch only this company name")

    r = sub.add_parser("run", help="(offline) build briefs and drafts from snapshots")
    r.add_argument("--snapshots", type=Path, default=Path("snapshots"))
    r.add_argument("--out", type=Path, default=Path("sample_output"))
    r.add_argument("--llm", action="store_true",
                   help="draft with claude-sonnet-5-5 (needs ANTHROPIC_API_KEY)")

    o = sub.add_parser("one", help="(online) fetch and run for one company")
    o.add_argument("--name", required=True)
    o.add_argument("--website", required=True)
    o.add_argument("--careers-url", default="")
    o.add_argument("--snapshots", type=Path, default=Path("snapshots"))
    o.add_argument("--out", type=Path, default=Path("output"))
    o.add_argument("--llm", action="store_true")

    k = sub.add_parser("picks", help="(offline) render hand-edited emails beside the "
                                     "generated drafts and run QA on them")
    k.add_argument("--snapshots", type=Path, default=Path("snapshots"))
    k.add_argument("--folder", type=Path, default=Path("sample_output/my-picks"))

    sub.add_parser("rubric", help="print the scoring rubric as Markdown")

    a = p.parse_args(argv)
    if a.cmd == "rubric":
        sys.stdout.write(render_rubric())
        return 0
    if a.cmd == "picks":
        from .picks import check_picks
        from .research import research_all

        research = {r.account.slug: r for r in research_all(a.snapshots)}
        for pick, md, r in check_picks(a.folder, research):
            (a.folder / f"{pick['slug']}.md").write_text(md)
            status = "PASS" if r.passed else "FAIL: " + "; ".join(r.failures)
            print(f"{pick['company']:<12} {r.word_count:>3} words  {status}")
        return 0
    if a.cmd == "fetch":
        from .fetch import Fetcher, snapshot_account

        fetcher = Fetcher()
        for acc in pipeline.load_accounts(a.accounts):
            if a.only and acc.name.lower() != a.only.lower():
                continue
            print(f"fetching {acc.name} ...", flush=True)
            snapshot_account(acc, a.snapshots, fetcher)
        return 0
    if a.cmd == "run":
        results = pipeline.run(a.snapshots, a.out, pipeline.maybe_llm(a.llm))
        _summary(results, a.out)
        return 0
    if a.cmd == "one":
        from .fetch import snapshot_account

        use_llm = pipeline.maybe_llm(a.llm)
        acc = Account(a.name, a.website, a.careers_url)
        folder = snapshot_account(acc, a.snapshots)
        tmp = folder.parent / ".one"
        tmp.mkdir(exist_ok=True)
        link = tmp / acc.slug
        if not link.exists():
            link.symlink_to(folder.resolve())
        results = pipeline.run(tmp, a.out, use_llm)
        link.unlink()
        _summary(results, a.out)
        return 0
    return 1


def _summary(results, out: Path) -> None:
    for i, (res, sc, checked, _) in enumerate(results, start=1):
        ok = sum(r.passed for _, r in checked)
        print(f"{i:>2}. {sc.grade} {sc.total:>3}  {res.account.name:<22} drafts passing QA: "
              f"{ok}/{len(checked)}")
    print(f"Wrote {out}/")
