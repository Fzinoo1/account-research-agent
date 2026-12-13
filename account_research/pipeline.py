"""Runs research -> score -> brief -> messages -> QA and writes the output folder."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import List, Optional, Tuple

from . import brief, llm, messages, qa
from .models import Draft, QAResult, Research, Score
from .research import research_all
from .score import score

Result = Tuple[Research, Score, List[Tuple[Draft, QAResult]], List[str]]


def draft_account(res: Research, use_llm: bool = False, client=None) -> Tuple[
        List[Tuple[Draft, QAResult]], List[str]]:
    log: List[str] = []
    template = messages.write_drafts(res)
    drafts = template
    if use_llm and template:
        try:
            got = llm.draft_with_claude(res, client=client)
        except llm.ClaudeDeclined as e:
            got = None
            log.append(f"Claude declined the request (category: {e}); skipped the Claude "
                       "writer for this account and used template drafts.")
        except Exception as e:  # network or API error: keep the template drafts
            got = None
            log.append(f"Claude writer error ({type(e).__name__}); used template drafts.")
        if got:
            by_variant = {d.variant: d for d in template}
            drafts = []
            for v, fallback in by_variant.items():
                d = next((x for x in got if x.variant == v), None)
                if d is None:
                    log.append(f"Claude returned no variant {v}; used template draft.")
                    drafts.append(fallback)
                    continue
                r = qa.check(d, res)
                if r.passed:
                    drafts.append(d)
                else:
                    rejected = " ".join(filter(None, [d.subject, d.body])).replace("\n", " ")
                    log.append(f"Claude draft {v} failed QA ({'; '.join(r.failures)}); "
                               f"used template draft. Rejected text: \"{rejected}\"")
                    drafts.append(fallback)
        elif got is None and not log:
            log.append("Claude returned no usable drafts; used template drafts.")
    if not drafts:
        log.append("No usable signals, so no drafts were written.")
    return [(d, qa.check(d, res)) for d in drafts], log


def run(snapshots: Path, out: Path, use_llm: bool = False, client=None) -> List[Result]:
    results: List[Result] = []
    for res in research_all(snapshots):
        sc = score(res)
        checked, log = draft_account(res, use_llm, client)
        results.append((res, sc, checked, log))
    results.sort(key=lambda r: (-r[1].total, -r[1].timing, r[0].account.name.lower()))
    write_outputs(results, out)
    if use_llm:
        # Keep the template drafts beside Claude's for comparison.
        (out / "messages_template").mkdir(parents=True, exist_ok=True)
        for res, _, _, _ in results:
            checked, log = draft_account(res)
            (out / "messages_template" / f"{res.account.slug}.md").write_text(
                render_messages(res, checked, log))
    return results


def render_messages(res: Research, checked, log) -> str:
    lines = [f"# {res.account.name}: draft messages", "",
             "Drafts for a person to review and edit. This tool never sends anything.", ""]
    if not checked:
        lines.append("No drafts: the research found no account-specific signal to open with.")
    elif messages.distinct_openings(res) < 3:
        n = messages.distinct_openings(res)
        lines += [f"Note: the research found only {n} usable opening fact"
                  f"{'' if n == 1 else 's'}, so some emails share an opening.", ""]
    for d, r in checked:
        title = "LinkedIn note" if d.channel == "linkedin" else f"Email {d.variant}"
        status = "PASS" if r.passed else "FAIL: " + "; ".join(r.failures)
        lines += [f"## {title}", "",
                  f"_QA: {status} | {r.word_count} words | signals: "
                  f"{', '.join(d.signal_ids)} | writer: {d.writer}_", ""]
        if d.subject:
            lines += [f"**Subject:** {d.subject}", ""]
        lines += [d.body, ""]
    if log:
        lines += ["## Writer log", ""] + [f"- {x}" for x in log]
    return "\n".join(lines).rstrip() + "\n"


def write_outputs(results: List[Result], out: Path) -> None:
    (out / "briefs").mkdir(parents=True, exist_ok=True)
    (out / "messages").mkdir(parents=True, exist_ok=True)
    report = []
    with open(out / "accounts_ranked.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rank", "company", "website", "grade", "total", "fit", "timing",
                    "open_roles", "top_teams", "ats", "top_reason", "snapshot_date",
                    "drafts_passed"])
        for rank, (res, sc, checked, log) in enumerate(results, start=1):
            slug = res.account.slug
            (out / "briefs" / f"{slug}.md").write_text(brief.render_brief(res, sc))
            (out / "messages" / f"{slug}.md").write_text(render_messages(res, checked, log))
            roles = res.first("open_roles")
            ats = res.first("ats")
            top = max(sc.lines, key=lambda x: (x.points / x.max_points, x.max_points))
            w.writerow([rank, res.account.name, res.account.website, sc.grade, sc.total,
                        sc.fit, sc.timing, roles.count if roles else "unknown",
                        "; ".join(s.value for s in res.by_kind("team")[:3]),
                        ats.value if ats else "", f"{top.criterion}: {top.reason}",
                        res.snapshot_date,
                        f"{sum(r.passed for _, r in checked)}/{len(checked)}"])
            report.append({"company": res.account.name, "drafts": [
                {"channel": d.channel, "variant": d.variant, "passed": r.passed,
                 "failures": r.failures, "word_count": r.word_count,
                 "signal_ids": d.signal_ids, "writer": d.writer} for d, r in checked],
                "log": log})
    (out / "qa_report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / "drafts.json").write_text(json.dumps(
        [{"company": res.account.name, "slug": res.account.slug, "log": log,
          "drafts": [asdict(d) for d, _ in checked]}
         for res, _, checked, log in results], indent=2) + "\n")
    (out / "research.json").write_text(json.dumps(
        [{"company": r.account.name, "snapshot_date": r.snapshot_date,
          "signals": [s.to_dict() for s in r.signals], "notes": r.notes,
          "score": {"fit": sc.fit, "timing": sc.timing, "grade": sc.grade,
                    "lines": [asdict(x) for x in sc.lines]}}
         for r, sc, _, _ in results], indent=2) + "\n")


def load_accounts(path: Path):
    from .models import Account

    with open(path, newline="") as f:
        return [Account(name=r["name"].strip(), website=r["website"].strip(),
                        careers_url=(r.get("careers_url") or "").strip())
                for r in csv.DictReader(f)]


def maybe_llm(flag: bool) -> Optional[bool]:
    if flag and not llm.api_key_available():
        raise SystemExit("--llm needs ANTHROPIC_API_KEY in .env or the environment.")
    return flag
