"""One-page account brief: signals, score, buyer roles, likely pain, first-call questions."""

from __future__ import annotations

import re
from typing import List, Tuple

from .models import Research, Score

ENGINEERING_RE = re.compile(
    r"engineer|r&d|research|\btech\b|technical|technology|product|data|\bai\b|\bml\b", re.I)


def buyer_roles(res: Research) -> List[str]:
    """Likely buyer roles, as job titles only. Never names or contact details."""
    roles = res.first("open_roles")
    n = roles.count if roles else 0
    top = res.get("team-1")
    technical = bool(top and ENGINEERING_RE.search(top.value))
    if n >= 100:
        out = ["VP Talent Acquisition", "Head of Recruiting Operations",
               "Director of Technical Recruiting" if technical else "Director of Recruiting",
               "Chief People Officer (economic sponsor)"]
    elif n >= 20:
        out = ["Head of Talent", "Recruiting Operations Lead", "VP People"]
    else:
        out = ["Head of People", "Head of Talent", "COO (owns hiring plan at smaller companies)"]
    return out


def pains(res: Research) -> List[Tuple[str, str, List[str]]]:
    """(key, sentence, signal_ids) for each likely pain, strongest first."""
    out = []
    roles = res.first("open_roles")
    n = roles.count if roles else 0
    if n >= 50:
        out.append(("volume", f"Recruiter capacity. {n} open roles means a heavy screening "
                    "and scheduling load per recruiter.", ["roles"]))
    t1 = res.get("team-1")
    if t1 and n and t1.count / n >= 0.25 and ENGINEERING_RE.search(t1.value):
        out.append(("technical", f"Technical screening. {t1.count} of {n} roles sit in "
                    f"{t1.value}, where first screens usually need engineer time.",
                    ["team-1", "roles"]))
    lc = res.first("location_count")
    if lc and lc.count >= 5:
        out.append(("locations", f"Coordination. Postings list {lc.count} locations, so "
                    "interviews cross time zones and local hiring rules.", ["loc-count"]))
    rec = res.first("recruiting_roles")
    if rec:
        out.append(("recruiting", f"A stretched talent team. The company is hiring {rec.count} "
                    "recruiting or talent roles itself.", ["recruiting"]))
    rp = res.first("recent_postings")
    if rp and rp.count >= 10:
        out.append(("recent", f"Pace. {rp.count} roles were first published in the 30 days "
                    "before the snapshot, so the pipeline is filling now.", ["recent"]))
    news = res.first("growth_news")
    if news:
        out.append(("news", "Growth pressure. Public pages describe growth or funding, "
                    "which usually comes with a hiring plan and a deadline.", [news.id]))
    if not out:
        out.append(("unknown", "Not enough public evidence to name a specific pain. "
                    "Qualify on the first call.", []))
    return out


def questions(res: Research) -> List[str]:
    roles = res.first("open_roles")
    n = roles.count if roles else 0
    qs = []
    for key, _, _ in pains(res):
        if key == "volume":
            qs.append(f"With {n} roles open, how many requisitions does each recruiter carry, "
                      "and where does most of their week go?")
        elif key == "technical":
            t1 = res.get("team-1")
            qs.append(f"For the {t1.count} {t1.value} roles, who runs the first screen, and "
                      "how long does it take to reach a shortlist?")
        elif key == "locations":
            qs.append(f"How do you schedule interviews across {res.first('location_count').count}"
                      " locations, and where does it slow down?")
        elif key == "recruiting":
            qs.append("You are hiring into the talent team itself. What should that team be "
                      "doing that it cannot get to today?")
        elif key == "recent":
            qs.append("A lot of roles went live in the last month. Is that pace planned to "
                      "continue next quarter?")
        elif key == "news":
            qs.append("How has the hiring plan changed since the growth described on your "
                      "site, and is the talent team sized for it?")
        if len(qs) == 2:
            break
    fallback = ["How many hires are planned for the next two quarters, and how is the talent "
                "team sized for that?",
                "Which part of the hiring process takes the most recruiter time today?"]
    while len(qs) < 2:
        qs.append(fallback[len(qs)])
    return qs


def _md(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def render_brief(res: Research, sc: Score) -> str:
    a = res.account
    lines = [
        f"# {a.name}: account brief",
        "",
        f"**Website:** {a.website}  ",
        f"**Grade:** {sc.grade} (total {sc.total}/100: fit {sc.fit}/50, timing {sc.timing}/50)  ",
        f"**Snapshot date:** {res.snapshot_date}  ",
        "**Seller:** AI recruiting software. Draft for review; nothing has been sent.",
        "",
        "## Signals",
        "",
        "| Signal | Value | Evidence | Source |",
        "|---|---|---|---|",
    ]
    for s in res.signals:
        if s.kind in ("team", "location") and not s.id.endswith(("-1", "-2", "-3")):
            continue
        val = s.value if s.kind != "growth_news" else (s.date or "undated")
        lines.append(f"| {s.kind.replace('_', ' ')} | {_md(val)} | {_md(s.evidence)} | "
                     f"[link]({s.source_url}) |")
    if not res.signals:
        lines.append("| none | | No usable signals found on public pages | |")
    lines += ["", "## Score", "", "| Axis | Criterion | Points | Reason |", "|---|---|---|---|"]
    for ln in sc.lines:
        lines.append(f"| {ln.axis} | {ln.criterion} | {ln.points}/{ln.max_points} | "
                     f"{_md(ln.reason)} |")
    lines += ["", "## Likely buyer roles (job titles only)", ""]
    lines += [f"- {r}" for r in buyer_roles(res)]
    lines += ["", "## Likely pain", ""]
    for _, text, ids in pains(res)[:4]:
        lines.append(f"- {text}" + (f" _(signals: {', '.join(ids)})_" if ids else ""))
    lines += ["", "## Two questions for a first call", ""]
    lines += [f"{i}. {q}" for i, q in enumerate(questions(res), start=1)]
    if res.notes:
        lines += ["", "## Research notes", ""] + [f"- {n}" for n in res.notes]
    return "\n".join(lines) + "\n"
