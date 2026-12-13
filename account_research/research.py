"""Turn saved snapshots into Signals. Reads files only; never touches the network."""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

from bs4 import BeautifulSoup

from . import ats
from .models import Account, Posting, Research, Signal

# Title keywords used only when the board gives no department for a posting.
TEAM_KEYWORDS = [
    ("People and Talent", r"recruit|talent|sourcer|people partner|\bhr\b|human resources"),
    ("Security", r"security|trust and safety"),
    ("Research", r"research scientist|researcher|research engineer"),
    ("Data", r"\bdata\b|analytics|machine learning|\bml\b"),
    ("Design", r"design"),
    ("Product", r"product manager|product lead|\bpm\b"),
    ("Engineering", r"engineer|developer|\bsre\b|infrastructure|software"),
    ("Sales", r"account executive|sales|\bsdr\b|\bbdr\b|business development|account manager"),
    ("Marketing", r"marketing|brand|content|communications|\bpr\b|growth"),
    ("Customer", r"customer|support|success|solutions|implementation"),
    ("Finance", r"finance|accounting|tax|treasury|controller|fp&a"),
    ("Legal", r"legal|counsel|compliance|privacy|policy"),
    ("Operations", r"operations|ops\b|program manager|chief of staff|workplace|facilities"),
]

RECRUITING_RE = re.compile(
    r"recruit|talent acquisition|talent partner|sourcer|sourcing|head of talent|"
    r"recruiting coordinator|talent operations|people operations", re.I)

NEWS_RE = re.compile(
    r"\b(raised|raises|raising|funding round|series [a-h]\b|valuation|valued at|"
    r"tender offer|\bipo\b|acquired|acquires|acquisition of|new office|"
    r"opens? (?:an? )?(?:new )?(?:office|hub|headquarters)|expands? (?:to|into) [A-Z]|"
    r"expansion (?:to|into)|expands? \S+(?: \S+){0,3} presence|"
    r"\d[\d,]*\+? (?:employees|people|staff|team members)|headcount|run-rate|"
    r"annual recurring revenue)", re.I)

# Sentences that are about a person rather than the company. They are dropped so that the
# research never stores names of individuals.
PERSON_RE = re.compile(
    r"\b(ceo|cfo|cto|coo|founder|co-founder|cofounder|president|chief \w+ officer|chair|"
    r"said|says|told|joins|joined|interview|podcast|keynote|speaker)\b|[\u201c\u201d]", re.I)

ROUND_RE = re.compile(r"\bSeries [A-H]\b", re.I)

MONTHS = ("january|february|march|april|may|june|july|august|september|october|"
          "november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec")
DATE_RES = [
    re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b"),
    re.compile(rf"\b({MONTHS})\.? (\d{{1,2}}),? (20\d\d)\b", re.I),
    re.compile(rf"\b(\d{{1,2}}) ({MONTHS})\.? (20\d\d)\b", re.I),
    re.compile(rf"\b({MONTHS})\.? (20\d\d)\b", re.I),
]
_MONTH_NUM = {m: i for i, ms in enumerate(
    [("jan", "january"), ("feb", "february"), ("mar", "march"), ("apr", "april"),
     ("may",), ("jun", "june"), ("jul", "july"), ("aug", "august"),
     ("sep", "sept", "september"), ("oct", "october"), ("nov", "november"),
     ("dec", "december")], start=1) for m in ms}


def find_date(text: str) -> Optional[str]:
    """First date in text as ISO (day 1 when only month and year are given)."""
    for i, rx in enumerate(DATE_RES):
        m = rx.search(text)
        if not m:
            continue
        g = m.groups()
        try:
            if i == 0:
                d = date(int(g[0]), int(g[1]), int(g[2]))
            elif i == 1:
                d = date(int(g[2]), _MONTH_NUM[g[0].lower()], int(g[1]))
            elif i == 2:
                d = date(int(g[2]), _MONTH_NUM[g[1].lower()], int(g[0]))
            else:
                d = date(int(g[1]), _MONTH_NUM[g[0].lower()], 1)
        except (ValueError, KeyError):
            continue
        return d.isoformat()
    return None


def classify_title(title: str) -> str:
    t = title.lower()
    for team, pattern in TEAM_KEYWORDS:
        if re.search(pattern, t):
            return team
    return "Other"


def split_locations(raw: str) -> List[str]:
    parts = re.split(r"\s*(?:•|;|\||/(?=\s))\s*", raw or "")
    return [p.strip(" ,") for p in parts if p.strip(" ,")]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def page_blocks(html: str) -> List[tuple]:
    """(block_text, context_text) for each paragraph-like element."""
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "nav", "footer", "form"]):
        t.decompose()
    out = []
    for el in soup.find_all(["p", "li", "h1", "h2", "h3", "h4", "a", "span", "div"]):
        if el.find(["p", "li", "div", "h1", "h2", "h3"]):
            continue  # keep leaf-ish blocks only
        text = _clean(el.get_text(" ", strip=True))
        if len(text) < 40 or len(text) > 400:
            continue
        # Date context: the element's own <time>, its parent's <time>, or the two
        # elements just before it (typically a dated heading). Never wider than that.
        ctx = []
        for holder in (el, el.parent):
            t = holder.find("time") if holder is not None else None
            if t is not None:
                ctx.append(t.get("datetime", "") + " " + t.get_text(" ", strip=True))
        for sib in el.find_previous_siblings(limit=2):
            st = sib.get_text(" ", strip=True)
            # a short dated label or heading, never another paragraph or list item
            if getattr(sib, "name", None) not in ("p", "li", None) and len(st) <= 40:
                ctx.append(st)
        out.append((text, " ".join(ctx)))
    return out


def news_sentences(html: str, company: str) -> List[tuple]:
    """(sentence, date or None) that mention growth or funding and refer to the company."""
    co = re.escape(company)
    # The company (or "we") must be the subject, so customer stories such as
    # "Acme grows 3x with Stripe" are not read as Stripe's own news.
    name_re = re.compile(
        rf"^(?:today,?\s+|in \d{{4}},?\s+)?(?:{co}|we|we're|we've|our)\b"
        rf"|\b{co}(?:'s)?\s+(?:has\s+|have\s+|today\s+)?(?:raised|raises|announc\w+|closes|"
        r"closed|secures|secured|acquires|acquired|opens|opened|expands|expanded|is valued|"
        r"was valued|reached|reaches|surpassed|grew|now has|employs|team)\b", re.I)
    found, seen = [], set()
    for block, ctx in page_blocks(html):
        for sent in re.split(r"(?<=[.!?])\s+", block):
            sent = sent.strip()
            if not (40 <= len(sent) <= 300):
                continue
            if not NEWS_RE.search(sent) or not name_re.search(sent):
                continue
            if PERSON_RE.search(sent):
                continue
            if "cookie" in sent.lower() or sent.lower() in seen:
                continue
            seen.add(sent.lower())
            found.append((sent, find_date(sent) or find_date(ctx)))
    return found


def _news_rank(item, snapshot: date) -> tuple:
    sent, d = item
    funding = 1 if re.search(r"raised|raises|funding|series [a-h]|valuation", sent, re.I) else 0
    recent = 1 if d and (snapshot - date.fromisoformat(d)).days <= 365 else 0
    return (-recent, -funding, -(int(d.replace("-", "")) if d else 0))


def load_index(folder: Path) -> dict:
    return json.loads((folder / "index.json").read_text())


def research_account(folder: Path) -> Research:
    index = load_index(folder)
    acc = Account(**index["account"])
    pages = [p for p in index["pages"] if p.get("file")]
    fetched = [p["fetched_at"][:10] for p in index["pages"] if p.get("fetched_at")]
    snapshot = max(fetched) if fetched else date.today().isoformat()
    snap_date = date.fromisoformat(snapshot)
    res = Research(account=acc, snapshot_date=snapshot, pages=pages)
    sig = res.signals

    for p in index["pages"]:
        if not p.get("robots_allowed", True):
            res.notes.append(f"Skipped by robots.txt: {p['url']}")

    # ATS and job board ------------------------------------------------
    ats_meta = None
    if (folder / "ats.json").exists():
        ats_meta = json.loads((folder / "ats.json").read_text())
        sig.append(Signal("ats", "ats", ats_meta["vendor"],
                          f"Careers page links to {ats_meta['seen_link']}",
                          ats_meta["seen_link"]))

    board = next((p for p in pages if p["kind"] == "job_board"), None)
    if ats_meta and board:
        text = (folder / board["file"]).read_text(encoding="utf-8", errors="replace")
        postings = ats.PARSERS[ats_meta["vendor"]](text)
        for post in postings:
            if not post.team:
                post.team = classify_title(post.title)
        res.postings = postings
        _posting_signals(res, postings, board["final_url"], ats_meta["vendor"], snap_date)
    elif ats_meta:
        res.notes.append(f"{ats_meta['vendor']} board seen but not readable; open roles unknown.")
    else:
        res.notes.append("No ATS link visible on the careers page; open roles unknown.")

    # Growth news ------------------------------------------------------
    news = []
    for p in pages:
        if p["kind"] in ("home", "about", "press", "blog") and p["file"].endswith(".html"):
            html = (folder / p["file"]).read_text(encoding="utf-8", errors="replace")
            news += [(s, d, p["final_url"]) for s, d in news_sentences(html, acc.name)]
    uniq = {}
    for s, d, u in news:
        uniq.setdefault(s.lower(), (s, d, u))
    ranked = sorted(uniq.values(), key=lambda x: _news_rank((x[0], x[1]), snap_date))
    for i, (s, d, u) in enumerate(ranked[:4], start=1):
        sig.append(Signal(f"news-{i}", "growth_news", s, s, u, date=d))
    return res


def _posting_signals(res: Research, postings: List[Posting], url: str, vendor: str,
                     snap: date) -> None:
    sig = res.signals
    n = len(postings)
    sig.append(Signal("roles", "open_roles", str(n),
                      f"{n} postings listed on the public {vendor} job board", url, count=n))
    if not n:
        return

    teams = Counter(p.team for p in postings)
    sig.append(Signal("team-count", "team_count", str(len(teams)),
                      f"Postings span {len(teams)} teams", url, count=len(teams)))
    for i, (team, c) in enumerate(teams.most_common(5), start=1):
        sig.append(Signal(f"team-{i}", "team", team, f"{c} open roles in {team}", url, count=c))

    locs = Counter(loc for p in postings for loc in split_locations(p.location))
    if locs:
        sig.append(Signal("loc-count", "location_count", str(len(locs)),
                          f"Postings list {len(locs)} distinct locations", url,
                          count=len(locs)))
        for i, (loc, c) in enumerate(locs.most_common(5), start=1):
            sig.append(Signal(f"loc-{i}", "location", loc, f"{c} open roles list {loc}", url,
                              count=c))

    dated = [p for p in postings if p.published]
    if dated:
        start = snap - timedelta(days=30)
        recent = [p for p in dated if date.fromisoformat(p.published) >= start]
        sig.append(Signal("recent", "recent_postings", str(len(recent)),
                          f"{len(recent)} of {len(dated)} dated postings were first published "
                          f"in the 30 days between {start.isoformat()} and {snap.isoformat()}", url,
                          count=len(recent)))

    rec = [p for p in postings if RECRUITING_RE.search(p.title)]
    if rec:
        titles = "; ".join(sorted({p.title for p in rec})[:3])
        plural = "" if len(rec) == 1 else "s"
        sig.append(Signal("recruiting", "recruiting_roles", str(len(rec)),
                          f"{len(rec)} open recruiting or talent role{plural}, e.g. {titles}",
                          url,
                          count=len(rec)))


def research_all(root: Path) -> List[Research]:
    return [research_account(f) for f in sorted(root.iterdir())
            if f.is_dir() and (f / "index.json").exists()]
