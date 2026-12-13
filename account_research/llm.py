"""Optional Claude writer. Used only with --llm and an ANTHROPIC_API_KEY in .env.

The model sees only the account's Signals, never raw pages. Every draft it returns still goes
through qa.check; a failing draft is replaced by the template draft for the same variant.
"""

from __future__ import annotations

import json
import os
from typing import List, Optional

from .models import Draft, Research

MODEL = "claude-sonnet-5-5"

SYSTEM = """You draft first-touch outbound messages for a Sales Development Representative who \
sells AI recruiting software (it screens applicants against role criteria and books interviews).
A person reviews every draft before anything is sent.

Rules:
- Use only facts from the SIGNALS JSON. Do not add numbers, funding rounds, vendors or claims \
that are not in it. Do not invent results or customer names for the seller.
- The first sentence of every body must state one specific signal.
- Each draft lists the signal ids it uses in signal_ids.
- Plain British English. No hype, no flattery, no fake familiarity (no "hope you're well", \
no "congrats", no "loved your post"). No em dashes or en dashes.
- Emails: subject plus body under 85 words in total. LinkedIn note: under 55 words, no subject.
- Sign emails with "[Your name]". Never include personal names or contact details.
Return exactly three emails (variants A, B, C, each opening with a different signal) and one \
LinkedIn note (variant "note")."""

SCHEMA = {
    "type": "object",
    "properties": {
        "drafts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "channel": {"type": "string", "enum": ["email", "linkedin"]},
                    "variant": {"type": "string", "enum": ["A", "B", "C", "note"]},
                    "subject": {"type": "string"},
                    "body": {"type": "string"},
                    "signal_ids": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["channel", "variant", "subject", "body", "signal_ids"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["drafts"],
    "additionalProperties": False,
}


def api_key_available() -> bool:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def make_client():
    import anthropic

    return anthropic.Anthropic()


def signals_payload(res: Research) -> str:
    return json.dumps({
        "company": res.account.name,
        "snapshot_date": res.snapshot_date,
        "signals": [{k: v for k, v in s.to_dict().items() if v is not None}
                    for s in res.signals],
    }, indent=2)


class ClaudeDeclined(Exception):
    """The model declined the request (stop_reason "refusal"). Not retried elsewhere."""

    def __init__(self, category: Optional[str] = None):
        self.category = category
        super().__init__(category or "no category given")


def draft_with_claude(res: Research, client=None) -> Optional[List[Draft]]:
    """Return Claude's drafts, or None if the reply was cut off or unusable.

    Raises ClaudeDeclined if the model declines. There is no refusal fallback: a declined
    request is not retried on another model.
    """
    client = client or make_client()
    response = client.messages.create(
        model=MODEL,
        max_tokens=8000,  # room for adaptive thinking plus four short drafts
        # No temperature: the user asked for the model default.
        system=SYSTEM,
        output_config={"format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": "SIGNALS:\n" + signals_payload(res)}],
    )
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        raise ClaudeDeclined(getattr(details, "category", None))
    if response.stop_reason == "max_tokens":
        return None
    text = next((b.text for b in response.content if b.type == "text"), "")
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    # Record the model named in the response.
    writer = getattr(response, "model", None) or MODEL
    return [Draft(channel=d["channel"], variant=d["variant"], subject=d["subject"],
                  body=d["body"].strip(), signal_ids=list(d["signal_ids"]), writer=writer)
            for d in data.get("drafts", [])]
