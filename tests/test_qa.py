import pytest

from account_research.messages import write_drafts
from account_research.models import Draft
from account_research.qa import check


def email(body, ids=("roles",), subject="Hiring at Acme Robotics"):
    return Draft("email", "A", subject, body, list(ids))


GOOD = ("Acme Robotics lists 24 open roles on its job board. Screening that many applicants "
        "takes recruiter time. We make AI recruiting software that screens and books "
        "interviews. Worth a short call?\n\n[Your name]")


def test_good_draft_passes(acme):
    r = check(email(GOOD), acme)
    assert r.passed, r.failures


def test_template_drafts_all_pass(acme):
    drafts = write_drafts(acme)
    assert [d.variant for d in drafts] == ["A", "B", "C", "note"]
    for d in drafts:
        r = check(d, acme)
        assert r.passed, (d.variant, r.failures, d.body)
    openings = {d.body.split(".")[0] for d in drafts[:3]}
    assert len(openings) == 3  # each email opens with a different signal


def test_fails_over_word_limit(acme):
    long = GOOD.replace("Worth a short call?", "Worth a short call? " + "More words here. " * 25)
    r = check(email(long), acme)
    assert not r.passed and any(f.startswith("too long") for f in r.failures)


def test_exactly_90_words_fails(acme):
    body = "Acme Robotics lists 24 open roles. " + " ".join(["word"] * 82)
    d = email(body, subject="Hiring note")
    assert check(d, acme).word_count == 90
    assert not check(d, acme).passed


def test_linkedin_limit_is_60(acme):
    body = "Acme Robotics lists 24 open roles. " + " ".join(["word"] * 55)
    r = check(Draft("linkedin", "note", "", body, ["roles"]), acme)
    assert any(f.startswith("too long") for f in r.failures)


@pytest.mark.parametrize("body", [
    "Your team is growing fast and hiring is hard. We make AI recruiting software. "
    "Worth a short call?",
    "Acme Robotics is a great company. We make AI recruiting software. Worth a short call?",
])
def test_fails_generic(acme, body):
    r = check(email(body), acme)
    assert any(f.startswith("generic") for f in r.failures)


def test_fails_when_fact_not_in_opening(acme):
    body = "Hiring is hard. Acme Robotics lists 24 open roles. Worth a short call?"
    r = check(email(body), acme)
    assert any("opening sentence" in f for f in r.failures)


@pytest.mark.parametrize("body,needle", [
    ("Acme Robotics lists 240 open roles on its job board. Worth a call?", "number 240"),
    ("Acme Robotics lists 24 open roles and cut time to hire by 40% last year.", "number 40"),
    ("Acme Robotics lists 24 open roles, all managed in Lever.", "ATS Lever"),
    ("Acme Robotics lists 24 open roles after its Series D.", "Series D"),
])
def test_fails_unsupported_claims(acme, body, needle):
    r = check(email(body), acme)
    assert any(f.startswith("unsupported") and needle in f for f in r.failures), r.failures


def test_fails_citing_missing_signal(acme):
    r = check(email(GOOD, ids=["roles", "news-9"]), acme)
    assert any("news-9" in f for f in r.failures)


def test_funding_claim_needs_funding_news(acme):
    acme.signals = [s for s in acme.signals if s.kind != "growth_news"]
    r = check(email("Acme Robotics lists 24 open roles since the new funding round."), acme)
    assert any("funding" in f for f in r.failures)


def test_supported_round_passes(acme):
    body = ("Acme Robotics lists 24 open roles after the Series C described on its site. "
            "Worth a short call?")
    assert check(email(body), acme).passed


@pytest.mark.parametrize("body,needle", [
    ("Acme Robotics lists 24 open roles \u2014 a lot. Worth a call?", "dash"),
    ("Acme Robotics lists 24 open roles. Our revolutionary tool helps.", "revolutionary"),
    ("Hope you're well! Acme Robotics lists 24 open roles.", "fake familiarity"),
    ("Acme Robotics lists 24 open roles. Congrats on the growth.", "congrats"),
])
def test_fails_style(acme, body, needle):
    r = check(email(body), acme)
    assert any(needle in f for f in r.failures), r.failures
