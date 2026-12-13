"""Polite, robots.txt-respecting fetcher that saves page snapshots.

This is the only module that touches the network. Everything downstream reads snapshots.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from . import ats
from .models import Account

USER_AGENT = (
    "account-research-agent/0.1 "
    "(+https://github.com/Fzinoo1/account-research-agent; public pages only; respects robots.txt)"
)
UA_TOKEN = "account-research-agent"
TIMEOUT = 15.0
MIN_DELAY = 1.0
MAX_BYTES = 5_000_000

# Fallback paths when the home page does not link to a page of that kind.
FALLBACK_PATHS = {
    "careers": ["/careers", "/jobs", "/careers/"],
    "about": ["/about", "/company", "/about-us"],
    "press": ["/newsroom", "/press", "/news"],
    "blog": ["/blog"],
}

# Words in a link's text or path that mark it as a page of that kind.
LINK_HINTS = {
    "careers": ["careers", "jobs", "join us", "work with us", "join the team"],
    "about": ["about", "company", "our story"],
    "press": ["newsroom", "press", "news"],
    "blog": ["blog"],
}

LISTING_HINTS = ["open roles", "open positions", "see all jobs", "view jobs", "all jobs",
                 "job openings", "search jobs", "view openings", "browse jobs", "open jobs"]


class Fetcher:
    def __init__(self, client: Optional[httpx.Client] = None, delay: float = MIN_DELAY):
        self.client = client or httpx.Client(
            headers={"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.8"},
            timeout=TIMEOUT,
            follow_redirects=False,
        )
        self.delay = delay
        self._robots: Dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}
        self._last: Dict[str, float] = {}

    # robots.txt -------------------------------------------------------
    def _robots_for(self, url: str) -> Optional[urllib.robotparser.RobotFileParser]:
        p = urlparse(url)
        root = f"{p.scheme}://{p.netloc}"
        if root not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(root + "/robots.txt")
            try:
                self._wait(p.netloc)
                r = self.client.get(root + "/robots.txt", follow_redirects=True)
                if r.status_code in (401, 403):
                    rp.disallow_all = True  # same rule as the standard library
                elif r.status_code >= 400:
                    rp.allow_all = True
                else:
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp.disallow_all = True  # cannot read robots.txt: do not fetch
            self._robots[root] = rp
        return self._robots[root]

    def allowed(self, url: str) -> bool:
        rp = self._robots_for(url)
        return rp.can_fetch(UA_TOKEN, url)

    def _wait(self, host: str) -> None:
        rp = self._robots.get(host)
        delay = self.delay
        if rp is not None:
            cd = rp.crawl_delay(UA_TOKEN)
            if cd:
                delay = max(delay, float(cd))
        elapsed = time.monotonic() - self._last.get(host, 0)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self._last[host] = time.monotonic()

    # fetching ---------------------------------------------------------
    def get(self, url: str) -> Tuple[dict, Optional[bytes]]:
        """Fetch one URL, following up to five redirects, checking robots.txt at each hop."""
        record = {"url": url, "final_url": url, "status": None, "content_type": "",
                  "robots_allowed": True, "fetched_at": _now(), "error": ""}
        current = url
        for _ in range(6):
            if not self.allowed(current):
                record.update(robots_allowed=False, final_url=current)
                return record, None
            self._wait(urlparse(current).netloc)
            try:
                r = self.client.get(current)
            except httpx.HTTPError as e:
                record["error"] = type(e).__name__
                return record, None
            if r.is_redirect and "location" in r.headers:
                current = urljoin(current, r.headers["location"])
                continue
            record.update(status=r.status_code, final_url=str(r.url),
                          content_type=r.headers.get("content-type", "").split(";")[0],
                          fetched_at=_now())
            if r.status_code != 200:
                return record, None
            return record, r.content[:MAX_BYTES]
        record["error"] = "too many redirects"
        return record, None


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def page_links(html: bytes, base_url: str) -> List[Tuple[str, str]]:
    """(absolute_url, link_text) for every href, src and action on the page."""
    soup = BeautifulSoup(html, "html.parser")
    out = []
    for tag in soup.find_all(["a", "link", "script", "iframe", "form"]):
        for attr in ("href", "src", "action"):
            v = tag.get(attr)
            if v and not v.startswith(("mailto:", "tel:", "javascript:", "#")):
                out.append((urljoin(base_url, v), tag.get_text(" ", strip=True)[:80]))
    return out


EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
URL_IN_TEXT = re.compile(r"https?:\\?/\\?/[^\s\"'<>]+")
LISTING_PATHS = ("jobs", "positions", "open-positions", "open-roles", "openings", "roles",
                 "search")


def ats_candidate_urls(html: bytes, base_url: str) -> List[str]:
    """URLs in the page's links, plus URLs written into the page's own embedded data.

    Many careers pages are built in JavaScript and carry their job links in a JSON blob
    rather than in <a> tags. Those links are still part of the careers page as served.
    """
    urls = [u for u, _ in page_links(html, base_url)]
    text = html.decode("utf-8", errors="replace")
    for m in URL_IN_TEXT.findall(text):
        m = m.replace("\\/", "/").split("\\u")[0].split("&quot;")[0]
        urls.append(m.rstrip("\\,;)"))
    return urls


def reduce_for_storage(kind: str, body: bytes, content_type: str) -> Tuple[bytes, str]:
    """What is written to disk. The full page is only used in memory.

    HTML pages keep their visible text and links; scripts, styles and images are dropped.
    An Ashby board page keeps only its embedded job board data, as JSON.
    """
    if "json" in content_type:
        return body, ".json"
    text = body.decode("utf-8", errors="replace")
    if text.lstrip().startswith(("{", "[")):
        try:
            json.loads(text)
            return body, ".json"  # already JSON, e.g. a stored board; keep as is
        except json.JSONDecodeError:
            pass
    if kind == "job_board" and "window.__appData" in text:
        board = (ats._ashby_app_data(text) or {}).get("jobBoard") or {}
        return json.dumps({"jobBoard": board}).encode(), ".json"
    soup = BeautifulSoup(text, "html.parser")
    for t in soup(["script", "style", "svg", "noscript", "iframe", "img", "picture",
                   "video", "source", "link", "meta"]):
        t.decompose()
    for t in soup.find_all(True):
        t.attrs = {k: v for k, v in t.attrs.items() if k in ("href", "datetime")}
        if str(t.attrs.get("href", "")).startswith("mailto:"):
            del t.attrs["href"]
    # Store no email addresses, not even generic ones such as press@.
    return EMAIL_RE.sub("[email removed]", str(soup)).encode(), ".html"


def _is_listing(url: str, text: str) -> bool:
    t = text.lower()
    last = urlparse(url).path.lower().rstrip("/").rsplit("/", 1)[-1]
    return any(h in t for h in LISTING_HINTS) or last in LISTING_PATHS


def _same_site(url: str, website: str) -> bool:
    a = urlparse(url).netloc.lower().removeprefix("www.")
    b = urlparse(website).netloc.lower().removeprefix("www.")
    return a == b or a.endswith("." + b)


def _pick_link(links, website: str, kind: str) -> Optional[str]:
    for url, text in links:
        if not _same_site(url, website):
            continue
        path = urlparse(url).path.lower().rstrip("/")
        last = path.rsplit("/", 1)[-1] if path else ""
        t = text.lower()
        for hint in LINK_HINTS[kind]:
            if last == hint.replace(" ", "-") or t == hint:
                return url.split("#")[0]
    return None


def snapshot_account(account: Account, root: Path, fetcher: Optional[Fetcher] = None) -> Path:
    """Fetch the account's public pages and write them under root/<slug>/."""
    fetcher = fetcher or Fetcher()
    out = root / account.slug
    out.mkdir(parents=True, exist_ok=True)
    pages: List[dict] = []

    def save(kind: str, url: str) -> Optional[bytes]:
        rec, body = fetcher.get(url)
        rec["kind"] = kind
        if body is not None:
            stored, ext = reduce_for_storage(kind, body, rec["content_type"])
            name = f"{kind}-{hashlib.sha1(url.encode()).hexdigest()[:10]}{ext}"
            (out / name).write_bytes(stored)
            rec["file"] = name
        pages.append(rec)
        return body

    home = save("home", account.website)
    home_links = page_links(home, account.website) if home else []

    def first_ok(kind: str, candidates: List[str]) -> Optional[Tuple[str, bytes]]:
        tried = set()
        for url in candidates:
            if not url or url in tried:
                continue
            tried.add(url)
            body = save(kind, url)
            if body:
                return url, body
        return None

    found: Dict[str, Tuple[str, bytes]] = {}
    for kind in ("careers", "about", "press", "blog"):
        cands = []
        if kind == "careers" and account.careers_url:
            cands.append(account.careers_url)
        cands.append(_pick_link(home_links, account.website, kind))
        cands += [urljoin(account.website, p) for p in FALLBACK_PATHS[kind]]
        hit = first_ok(kind, cands)
        if hit:
            found[kind] = hit
        if kind == "press" and hit:
            break  # a press page is enough; skip the blog

    # ATS: look at the careers page, then at most two job listing pages it links to.
    if "careers" in found:
        url, body = found["careers"]
        final = next(p["final_url"] for p in reversed(pages) if p["kind"] == "careers")
        hit = ats.detect_ats(ats_candidate_urls(body, final))
        if not hit:
            sites = (account.website, final)
            links = page_links(body, final)
            listings = []
            for u, t in links:
                u = u.split("#")[0]
                if u != final and u not in listings and any(_same_site(u, s) for s in sites) \
                        and _is_listing(u, t):
                    listings.append(u)
            for listing in listings[:2]:
                lbody = save("careers_listing", listing)
                if lbody:
                    hit = ats.detect_ats(ats_candidate_urls(lbody, listing))
                    if hit:
                        break
        if hit:
            vendor, board, seen_in = hit
            feed = ats.board_feed_url(vendor, board, seen_in)
            meta = {"vendor": vendor, "board": board, "seen_link": seen_in, "feed_url": feed}
            (out / "ats.json").write_text(json.dumps(meta, indent=2))
            if feed:
                save("job_board", feed)

    index = {"account": {"name": account.name, "website": account.website,
                         "careers_url": account.careers_url},
             "user_agent": USER_AGENT, "pages": pages}
    (out / "index.json").write_text(json.dumps(index, indent=2))
    return out
