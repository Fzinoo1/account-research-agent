"""Plain data classes shared by every step of the pipeline."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


@dataclass
class Account:
    name: str
    website: str
    careers_url: str = ""

    @property
    def slug(self) -> str:
        return slugify(self.name)


@dataclass
class Signal:
    """One fact found on a public page, with the evidence it rests on."""

    id: str
    kind: str
    value: str
    evidence: str
    source_url: str
    count: Optional[int] = None
    date: Optional[str] = None  # ISO date when the source gives one

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Posting:
    title: str
    team: str
    location: str
    published: Optional[str] = None  # ISO date


@dataclass
class Research:
    account: Account
    snapshot_date: str  # ISO date of the newest fetch
    signals: List[Signal] = field(default_factory=list)
    postings: List[Posting] = field(default_factory=list)
    pages: List[dict] = field(default_factory=list)  # snapshot index entries used
    notes: List[str] = field(default_factory=list)

    def by_kind(self, kind: str) -> List[Signal]:
        return [s for s in self.signals if s.kind == kind]

    def first(self, kind: str) -> Optional[Signal]:
        found = self.by_kind(kind)
        return found[0] if found else None

    def get(self, signal_id: str) -> Optional[Signal]:
        for s in self.signals:
            if s.id == signal_id:
                return s
        return None


@dataclass
class ScoreLine:
    axis: str  # "fit" or "timing"
    criterion: str
    points: int
    max_points: int
    reason: str


@dataclass
class Score:
    fit: int
    timing: int
    grade: str
    lines: List[ScoreLine]

    @property
    def total(self) -> int:
        return self.fit + self.timing


@dataclass
class Draft:
    channel: str  # "email" or "linkedin"
    variant: str  # "A", "B", "C" or "note"
    subject: str
    body: str
    signal_ids: List[str]
    writer: str = "template"


@dataclass
class QAResult:
    passed: bool
    failures: List[str]
    word_count: int
