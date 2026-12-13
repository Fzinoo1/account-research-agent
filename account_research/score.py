"""Explicit fit and timing rubric. RUBRIC.md is generated from the data below."""

from __future__ import annotations

from datetime import date
from typing import List

from .models import Research, Score, ScoreLine

# (lower bound, points); first band whose lower bound is met wins.
OPEN_ROLE_BANDS = [(200, 25), (100, 20), (50, 15), (20, 10), (5, 5), (0, 0)]
TEAM_BANDS = [(5, 10), (3, 6), (1, 2), (0, 0)]
LOCATION_BANDS = [(5, 10), (2, 5), (1, 2), (0, 0)]
ATS_POINTS = 5
NEWS_RECENT, NEWS_OLDER, NEWS_WINDOW_DAYS = 20, 8, 365
RECRUITING_POINTS = 15
RECENT_SHARE_BANDS = [(0.30, 15), (0.10, 8), (0.0, 0)]
GRADES = [(70, "A"), (45, "B"), (0, "C")]

FIT_MAX = 25 + 10 + 10 + ATS_POINTS
TIMING_MAX = NEWS_RECENT + RECRUITING_POINTS + 15


def _band(value, bands) -> int:
    for lower, pts in bands:
        if value >= lower:
            return pts
    return 0


def grade_for(total: int) -> str:
    for lower, g in GRADES:
        if total >= lower:
            return g
    return "C"


def score(res: Research) -> Score:
    lines: List[ScoreLine] = []

    roles = res.first("open_roles")
    n = roles.count if roles else None
    lines.append(ScoreLine(
        "fit", "Open roles", _band(n, OPEN_ROLE_BANDS) if n is not None else 0, 25,
        f"{n} open roles on the public job board" if n is not None
        else "Open roles unknown (no readable job board linked from careers page)"))

    tc = res.first("team_count")
    t = tc.count if tc else 0
    top = ", ".join(s.value for s in res.by_kind("team")[:3])
    lines.append(ScoreLine("fit", "Teams hiring", _band(t, TEAM_BANDS), 10,
                           f"{t} teams hiring" + (f", largest: {top}" if top else "")))

    lc = res.first("location_count")
    loc_n = lc.count if lc else 0
    lines.append(ScoreLine("fit", "Distinct locations", _band(loc_n, LOCATION_BANDS), 10,
                           f"{loc_n} distinct locations in postings"))

    a = res.first("ats")
    lines.append(ScoreLine("fit", "ATS visible", ATS_POINTS if a else 0, ATS_POINTS,
                           f"Careers page links to {a.value}" if a
                           else "No ATS link visible on careers page"))

    # timing
    snap = date.fromisoformat(res.snapshot_date)
    news = res.by_kind("growth_news")
    recent = [s for s in news
              if s.date and 0 <= (snap - date.fromisoformat(s.date)).days <= NEWS_WINDOW_DAYS]
    if recent:
        pts, why = NEWS_RECENT, f"Dated {recent[0].date}: \"{_short(recent[0].value)}\""
    elif news:
        pts, why = NEWS_OLDER, f"Undated or older than 12 months: \"{_short(news[0].value)}\""
    else:
        pts, why = 0, "No growth or funding news found on about, press or blog pages"
    lines.append(ScoreLine("timing", "Growth or funding news", pts, NEWS_RECENT, why))

    r = res.first("recruiting_roles")
    lines.append(ScoreLine("timing", "Hiring recruiters", RECRUITING_POINTS if r else 0,
                           RECRUITING_POINTS,
                           r.evidence if r else "No open recruiting or talent roles found"))

    rp = res.first("recent_postings")
    if rp and n:
        share = rp.count / n
        lines.append(ScoreLine("timing", "Postings in last 30 days",
                               _band(share, RECENT_SHARE_BANDS), 15,
                               f"{rp.count} of {n} postings ({share:.0%}) first published "
                               "in the 30 days before the snapshot"))
    else:
        lines.append(ScoreLine("timing", "Postings in last 30 days", 0, 15,
                               "Posting dates not available from this job board"))

    fit = sum(x.points for x in lines if x.axis == "fit")
    timing = sum(x.points for x in lines if x.axis == "timing")
    return Score(fit=fit, timing=timing, grade=grade_for(fit + timing), lines=lines)


def _short(text: str, n: int = 110) -> str:
    return text if len(text) <= n else text[: n - 3].rstrip() + "..."


def render_rubric() -> str:
    def bands(b, unit=""):
        return "; ".join(f"{lo}{unit}+ = {p}" for lo, p in b)

    share = "; ".join(f"{int(lo * 100)}%+ = {p}" for lo, p in RECENT_SHARE_BANDS)
    grades = "; ".join(f"{g} = {lo}+" for lo, g in GRADES)
    return f"""# Scoring rubric

Generated from `account_research/score.py` by `python -m account_research rubric`.
A test fails if this file and the code disagree.

The seller offers AI recruiting software. An account is a good **fit** when its hiring is
large and complex enough that recruiters are stretched. The **timing** is good when there is
a visible reason to reach out now.

## Fit (max {FIT_MAX})

| Criterion | Points | Why it matters |
|---|---|---|
| Open roles on the public job board | {bands(OPEN_ROLE_BANDS)}; unknown = 0 | Volume is the main driver of recruiter workload |
| Teams hiring | {bands(TEAM_BANDS)} | Many teams means many hiring managers and role types |
| Distinct locations | {bands(LOCATION_BANDS)} | Multi-site hiring adds scheduling and compliance work |
| ATS visible on careers page | {ATS_POINTS} | The integration path is known before the first call |

## Timing (max {TIMING_MAX})

| Criterion | Points | Why it matters |
|---|---|---|
| Growth or funding news | dated within {NEWS_WINDOW_DAYS} days of snapshot = {NEWS_RECENT}; older or undated = {NEWS_OLDER}; none = 0 | New money or expansion usually means a hiring plan |
| Open recruiting or talent roles | {RECRUITING_POINTS} | The talent team itself is growing or stretched |
| Share of postings first published in the 30 days before the snapshot | {share}; dates unavailable = 0 | Shows hiring is active now, not stale |

## Grade

Total = fit + timing. {grades}.
Ranking: total, then timing, then company name.

Every score line in a brief carries the number or quote it used.
"""
