"""The tool drafts only. It must have no way to send or to collect personal data."""

import re
from pathlib import Path

PKG = Path(__file__).resolve().parent.parent / "account_research"


def test_no_sending_code():
    src = "\n".join(p.read_text() for p in PKG.glob("*.py"))
    for banned in ["smtplib", "sendgrid", "mailgun", "send_message", "gmail", "slack_sdk"]:
        assert banned not in src.lower(), banned


def test_no_linkedin_fetching():
    src = (PKG / "fetch.py").read_text().lower()
    assert "linkedin" not in src


def test_buyer_roles_are_titles_only(acme):
    from account_research.brief import buyer_roles

    for role in buyer_roles(acme):
        assert "@" not in role and not re.search(r"\d", role)
