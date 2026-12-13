"""Quality check for drafts. A draft fails if it is generic, unsupported, too long or hypey."""

from __future__ import annotations

import re
from typing import List, Set

from .ats import ATS_VENDORS
from .models import Draft, QAResult, Research

EMAIL_MAX_WORDS = 90  # must be under this
LINKEDIN_MAX_WORDS = 60

HYPE_WORDS = [
    "revolutionary", "revolutionise", "revolutionize", "game-changing", "game changer",
    "cutting-edge", "best-in-class", "world-class", "supercharge", "skyrocket", "10x",
    "unlock", "synergy", "disrupt", "seamless", "seamlessly", "turbocharge", "unparalleled",
    "next-level", "magic", "incredible", "amazing", "massive", "rockstar", "ninja",
    "guaranteed", "transformative", "effortless", "explosive",
]
FAKE_FAMILIARITY = [
    "hope you're well", "hope you are well", "hope this finds you", "hope all is well",
    "loved your post", "loved your recent", "as we discussed", "great chatting",
    "great to connect again", "following your journey", "big fan", "i've been following",
    "as you know", "following up on our", "my friend", "congrats", "congratulations",
    "long time no", "we spoke", "you mentioned",
]
FUNDING_WORDS = re.compile(r"\b(raised|raise|funding|funded|valuation|investors?|round)\b", re.I)
FUNDING_IN_RESEARCH = re.compile(r"raised|raises|funding|series [a-h]|valuation|investors?",
                                 re.I)
ROUND_RE = re.compile(r"\bseries [a-h]\b", re.I)
NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9$£€%'’&.,-]*[A-Za-z0-9]+[A-Za-z0-9$£€%'’&.,-]*", text))


def _norm_num(s: str) -> str:
    return s.replace(",", "").rstrip(".")


def research_numbers(res: Research) -> Set[str]:
    nums = set()
    for s in res.signals:
        for text in (s.value, s.evidence):
            nums |= {_norm_num(n) for n in NUMBER_RE.findall(text)}
        if s.count is not None:
            nums.add(str(s.count))
    return nums


def research_text(res: Research) -> str:
    return " ".join(f"{s.value} {s.evidence}" for s in res.signals).lower()


def fact_tokens(res: Research, signal_id: str) -> List[str]:
    """Strings whose presence in a draft shows it uses this signal."""
    s = res.get(signal_id)
    if s is None:
        return []
    if s.kind == "growth_news":
        words = s.value.split()
        windows = [" ".join(words[i:i + 5]) for i in range(max(1, len(words) - 4))]
        return [w.lower() for w in windows] + [r.lower() for r in ROUND_RE.findall(s.value)]
    toks = []
    if s.kind in ("team", "location", "ats"):
        toks.append(s.value.lower())
    if s.count is not None:
        toks.append(str(s.count))
    return toks


def _contains(text: str, token: str) -> bool:
    if token.isdigit():
        return re.search(rf"(?<![\d,.]){token}(?![\d])", text.replace(",", "")) is not None
    return token in text


def check(draft: Draft, res: Research) -> QAResult:
    fails: List[str] = []
    full = f"{draft.subject}\n{draft.body}" if draft.subject else draft.body
    low = full.lower()

    # 1. length
    wc = word_count(full)
    limit = LINKEDIN_MAX_WORDS if draft.channel == "linkedin" else EMAIL_MAX_WORDS
    if wc >= limit:
        fails.append(f"too long: {wc} words (limit is under {limit})")

    # 2. generic
    missing = [i for i in draft.signal_ids if res.get(i) is None]
    if missing:
        fails.append(f"unsupported: cites signals not in research: {', '.join(missing)}")
    tokens = [t for i in draft.signal_ids for t in fact_tokens(res, i)]
    if not draft.signal_ids or not any(_contains(low, t) for t in tokens):
        fails.append("generic: no account-specific fact from the research appears in the text")
    else:
        opening = re.split(r"(?<=[.!?])\s", draft.body.strip(), maxsplit=1)[0].lower()
        if not any(_contains(opening, t) for t in tokens):
            fails.append("generic: the opening sentence does not use a research signal")

    # 3. unsupported claims
    known = research_numbers(res)
    for n in NUMBER_RE.findall(full):
        if _norm_num(n) not in known:
            fails.append(f"unsupported: number {n} is not in the research")
    ats = res.first("ats")
    for vendor in ATS_VENDORS:
        if re.search(rf"\b{re.escape(vendor)}\b", full, re.I) and (
                not ats or ats.value != vendor):
            fails.append(f"unsupported: names ATS {vendor}, which the research did not find")
    rtext = research_text(res)
    for rnd in ROUND_RE.findall(full):
        if rnd.lower() not in rtext:
            fails.append(f"unsupported: mentions {rnd}, which the research did not find")
    if FUNDING_WORDS.search(full) and not any(
            FUNDING_IN_RESEARCH.search(s.value) for s in res.by_kind("growth_news")):
        fails.append("unsupported: mentions funding, but the research found no funding news")

    # 4. style
    if "\u2014" in full or "\u2013" in full:
        fails.append("style: contains an em or en dash")
    for w in HYPE_WORDS:
        if re.search(rf"\b{re.escape(w)}\b", low):
            fails.append(f"style: hype word '{w}'")
    for p in FAKE_FAMILIARITY:
        if p in low.replace("’", "'"):
            fails.append(f"style: fake familiarity '{p}'")

    return QAResult(passed=not fails, failures=fails, word_count=wc)
