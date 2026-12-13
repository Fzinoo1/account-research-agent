"""Applicant tracking system (ATS) detection and public job board parsing.

Detection looks only at links that appear on the company's own careers page.
Parsing covers the three ATSs whose public boards can be read without JavaScript:
Greenhouse and Lever (public JSON board feeds) and Ashby (the board page's embedded data).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from .models import Posting

# vendor -> regex over a URL. Group 1, when present, is the board name.
ATS_PATTERNS: Dict[str, str] = {
    "Greenhouse": r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([A-Za-z0-9_-]+)",
    "Lever": r"jobs(?:\.eu)?\.lever\.co/([A-Za-z0-9_.-]+)",
    "Ashby": r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)",
    "Workday": r"([a-z0-9-]+)\.wd\d+\.myworkdayjobs\.com",
    "SmartRecruiters": r"(?:jobs|careers)\.smartrecruiters\.com/([A-Za-z0-9_-]+)",
    "Workable": r"apply\.workable\.com/([A-Za-z0-9_-]+)",
    "Teamtailor": r"([a-z0-9-]+)\.teamtailor\.com",
    "Personio": r"([a-z0-9-]+)\.jobs\.personio\.(?:de|com)",
    "Recruitee": r"([a-z0-9-]+)\.recruitee\.com",
    "BambooHR": r"([a-z0-9-]+)\.bamboohr\.com/(?:careers|jobs)",
    "iCIMS": r"([a-z0-9-]+)\.icims\.com",
    "Jobvite": r"jobs\.jobvite\.com/([A-Za-z0-9_-]+)",
    "Gem": r"jobs\.gem\.com/([A-Za-z0-9_-]+)",
}

ATS_VENDORS = sorted(ATS_PATTERNS)

# Path fragments that are not board names.
_NOT_BOARDS = {"embed", "jobs", "job_board", "v1", "api", "static", "assets", "careers"}


def detect_ats(urls: List[str]) -> Optional[Tuple[str, str, str]]:
    """Return (vendor, board, matching_url) for the first ATS link found, else None.

    Vendors with a readable board are preferred when several appear.
    """
    hits = []
    for url in urls:
        for vendor, pattern in ATS_PATTERNS.items():
            m = re.search(pattern, url, re.I)
            if m:
                board = m.group(1) if m.groups() else ""
                if board.lower() in _NOT_BOARDS:
                    continue
                hits.append((vendor, board, url))
    if not hits:
        return None
    readable = [h for h in hits if h[0] in ("Greenhouse", "Lever", "Ashby")]
    return (readable or hits)[0]


def board_feed_url(vendor: str, board: str, matching_url: str) -> Optional[str]:
    """The public board URL the tool reads for postings, or None if unsupported."""
    if vendor == "Greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{board}/departments"
    if vendor == "Lever":
        host = "api.eu.lever.co" if ".eu.lever.co" in matching_url else "api.lever.co"
        return f"https://{host}/v0/postings/{board}?mode=json"
    if vendor == "Ashby":
        return f"https://jobs.ashbyhq.com/{board}"
    return None


def _iso_date(value) -> Optional[str]:
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except (ValueError, OSError):
        return None


def parse_greenhouse(text: str) -> List[Posting]:
    data = json.loads(text)
    depts = {d["id"]: d for d in data.get("departments", [])}

    def top_name(dept_id) -> str:
        d = depts.get(dept_id)
        while d and d.get("parent_id") in depts:
            d = depts[d["parent_id"]]
        return d["name"] if d else ""

    seen = {}
    for d in data.get("departments", []):
        for job in d.get("jobs", []):
            if job["id"] in seen:
                continue
            seen[job["id"]] = Posting(
                title=job.get("title", "").strip(),
                team=top_name(d["id"]) if d["name"] != "No Department" else "",
                location=((job.get("location") or {}).get("name") or "").strip(),
                published=_iso_date(job.get("first_published") or job.get("updated_at")),
            )
    return list(seen.values())


def parse_lever(text: str) -> List[Posting]:
    data = json.loads(text)
    if not isinstance(data, list):
        return []
    out = []
    for job in data:
        cats = job.get("categories") or {}
        out.append(
            Posting(
                title=(job.get("text") or "").strip(),
                team=(cats.get("department") or cats.get("team") or "").strip(),
                location=(cats.get("location") or "").strip(),
                published=_iso_date(job.get("createdAt")),
            )
        )
    return out


def _ashby_app_data(html: str) -> dict:
    i = html.find("window.__appData")
    if i < 0:
        return {}
    s = html[i:]
    s = s[s.index("{"):]
    data, _ = json.JSONDecoder().raw_decode(s)
    return data


def parse_ashby(text: str) -> List[Posting]:
    try:
        data = json.loads(text)  # stored snapshot: {"jobBoard": ...}
    except json.JSONDecodeError:
        data = _ashby_app_data(text)  # the live board page
    board = (data or {}).get("jobBoard") or {}
    teams = {t["id"]: t for t in board.get("teams", [])}

    def top_name(team_id) -> str:
        t = teams.get(team_id)
        while t and t.get("parentTeamId") in teams:
            t = teams[t["parentTeamId"]]
        return (t.get("externalName") or t.get("name")) if t else ""

    return [
        Posting(
            title=(j.get("title") or "").strip(),
            team=top_name(j.get("teamId")),
            location=(j.get("locationName") or "").strip(),
            published=None,  # Ashby's board page does not expose a date
        )
        for j in board.get("jobPostings", [])
    ]


PARSERS = {"Greenhouse": parse_greenhouse, "Lever": parse_lever, "Ashby": parse_ashby}
