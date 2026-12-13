"""Template message writer. Deterministic and offline: fills plain templates from Signals."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional

from .brief import ENGINEERING_RE
from .models import Draft, Research

OFFER = ("We make AI recruiting software that screens applicants against your criteria and "
         "books interviews, so recruiters spend their time on shortlisted people.")
CTAS = ["Worth a short call to see if it fits?",
        "Open to a short call to compare notes?",
        "If useful, I can send a short overview first."]
SIGN_OFF = "[Your name]"
NEWS_SUBJECTS = ["Hiring plans at {co}", "{co}'s next hires", "After the news at {co}"]


@dataclass
class Hook:
    key: str
    signal_ids: List[str]
    opening: str
    follow: str
    subject: str


def _possessive(name: str) -> str:
    return name + ("'" if name.endswith("s") else "'s")


def hooks(res: Research) -> List[Hook]:
    """Every opening the research can support, strongest first."""
    co = res.account.name
    out: List[Hook] = []
    roles = res.first("open_roles")
    n = roles.count if roles else 0
    tc = res.first("team_count")
    if n:
        teams = f", across {tc.count} teams" if tc and tc.count > 1 else ""
        out.append(Hook("volume", ["roles"] + (["team-count"] if teams else []),
                        f"{co} lists {n} open roles on its job board{teams}.",
                        "At that volume, screening applicants and booking interviews usually "
                        "take most of a recruiter's week.",
                        f"{n} open roles at {co}"))
    t1 = res.get("team-1")
    if t1 and n and t1.count >= 3 and t1.value != "Other":
        tech = ENGINEERING_RE.search(t1.value)
        out.append(Hook("team", ["team-1", "roles"],
                        f"{t1.count} of the {n} open roles at {co} are in {t1.value}.",
                        "First screens for those roles often pull engineers away from their "
                        "own work." if tech else
                        "First screens for that many similar roles take a lot of recruiter "
                        "time.",
                        f"{t1.value} hiring at {co}"))
    lc, l1, l2 = res.first("location_count"), res.get("loc-1"), res.get("loc-2")
    if lc and lc.count >= 3 and l1 and l2:
        out.append(Hook("locations", ["loc-count", "loc-1", "loc-2"],
                        f"{_possessive(co)} open roles span {lc.count} locations, including "
                        f"{l1.value} and {l2.value}.",
                        "Hiring across sites means interviews across time zones and different "
                        "local rules.",
                        f"Hiring across {lc.count} locations"))
    rec = res.first("recruiting_roles")
    if rec:
        body = (f"{co} lists {rec.count} open recruiting or talent roles of its own."
                if rec.count > 1 else
                f"{co} lists 1 open recruiting or talent role on its job board.")
        out.append(Hook("recruiting", ["recruiting"], body,
                        "Growing the talent team usually means the current recruiters are "
                        "stretched.",
                        f"{co} talent team"))
    rp = res.first("recent_postings")
    if rp and rp.count >= 5:
        out.append(Hook("recent", ["recent"],
                        f"{rp.count} of {_possessive(co)} open roles were first posted in the "
                        "last 30 days.",
                        "That pace puts pressure on screening and scheduling.",
                        f"New roles at {co}"))
    for i, news in enumerate(res.by_kind("growth_news"), start=1):
        if len(news.value.split()) <= 28 and '"' not in news.value:
            end = "" if news.value.endswith((".", "!", "?")) else "."
            out.append(Hook(f"news{i}", [news.id], f'Your site says: "{news.value}"{end}',
                            "News like that often comes with a hiring plan and a deadline.",
                            NEWS_SUBJECTS[(i - 1) % 3].format(co=co)))
    ats = res.first("ats")
    if ats and not out:
        # Last resort when the board could not be read: the ATS itself is the only fact.
        out.append(Hook("ats", ["ats"],
                        f"{_possessive(co)} careers page links to a {ats.value} job board.",
                        "Teams that hire through an ATS often still screen applicants by "
                        "hand.",
                        f"Hiring at {co}"))
    return out


def _email(hook: Hook, variant: str, cta: str, extra: Optional[str] = None,
           extra_ids: Optional[List[str]] = None) -> Draft:
    parts = [hook.opening, hook.follow, OFFER]
    if extra:
        parts.append(extra)
    parts.append(cta)
    body = " ".join(parts) + f"\n\n{SIGN_OFF}"
    return Draft("email", variant, hook.subject, body, hook.signal_ids + (extra_ids or []))


PREFERENCE = {
    "A": ["volume", "team", "recent", "locations", "recruiting", "news", "ats"],
    "B": ["team", "locations", "volume", "recent", "recruiting", "news", "ats"],
    "C": ["news", "recruiting", "recent", "locations", "team", "volume", "ats"],
}


def _ordered(pref: List[str], available) -> List[str]:
    keys = []
    for k in pref:
        keys += sorted(a for a in available if a == k or (k == "news" and a.startswith("news")))
    return keys


def write_drafts(res: Research) -> List[Draft]:
    available = {h.key: h for h in hooks(res)}
    if not available:
        return []
    used, drafts = set(), []
    ats = res.first("ats")
    for i, variant in enumerate(("A", "B", "C")):
        order = _ordered(PREFERENCE[variant], available)
        key = next((k for k in order if k not in used), order[0])
        used.add(key)
        extra, extra_ids = None, None
        if variant == "B" and ats and key != "ats":
            extra, extra_ids = (f"How much of your screening happens inside {ats.value} "
                                "today?"), ["ats"]
        drafts.append(_email(available[key], variant, CTAS[i], extra, extra_ids))
    best = next(iter(available.values()))
    note = (f"{best.opening} I work with talent teams on AI screening and interview "
            "scheduling. Glad to connect if that is useful.")
    drafts.append(Draft("linkedin", "note", "", note, best.signal_ids))
    return [_tidy(d) for d in drafts]


def distinct_openings(res: Research) -> int:
    return len(hooks(res))


def _tidy(d: Draft) -> Draft:
    d.body = re.sub(r"[ \t]+", " ", d.body).strip()
    return d
