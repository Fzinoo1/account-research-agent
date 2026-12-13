from account_research.ats import detect_ats, parse_greenhouse
from account_research.research import classify_title, find_date, split_locations


def test_detect_ats_from_careers_links():
    urls = ["https://acme.example/about", "https://jobs.lever.co/acme/123", ]
    assert detect_ats(urls)[:2] == ("Lever", "acme")
    assert detect_ats(["https://boards.greenhouse.io/embed/job_board?for=acme"])[:2] == (
        "Greenhouse", "acme")
    assert detect_ats(["https://jobs.ashbyhq.com/acme"])[:2] == ("Ashby", "acme")
    assert detect_ats(["https://acme.wd5.myworkdayjobs.com/en-US/careers"])[0] == "Workday"
    assert detect_ats(["https://acme.example/jobs"]) is None


def test_readable_ats_preferred():
    hit = detect_ats(["https://acme.wd1.myworkdayjobs.com/x", "https://jobs.lever.co/acme"])
    assert hit[0] == "Lever"


def test_open_roles_teams_locations(acme):
    assert acme.first("open_roles").count == 24
    teams = {s.value: s.count for s in acme.by_kind("team")}
    assert teams == {"R&D": 14, "Sales": 6, "Operations": 3, "Design": 1}
    assert acme.first("location_count").count == 6
    assert acme.first("ats").value == "Greenhouse"


def test_recent_and_recruiting(acme):
    assert acme.first("recent_postings").count == 12
    assert "30 days" in acme.first("recent_postings").evidence
    assert acme.first("recruiting_roles").count == 2


def test_growth_news_is_verbatim_dated_and_filtered(acme):
    news = acme.by_kind("growth_news")
    texts = [s.value for s in news]
    assert texts[0].startswith("Acme Robotics raised $120 million in a Series C round")
    assert news[0].date == "2026-10-02"
    assert not any("cookies" in t for t in texts)
    assert not any("other vendors" in t for t in texts)  # not about the company


def test_robots_skip_is_noted(acme):
    assert any("robots.txt" in n for n in acme.notes)


def test_helpers():
    assert find_date("Posted 3 March 2026") == "2026-03-03"
    assert find_date("Nov 2025 update") == "2025-11-01"
    assert split_locations("New York, NY • Remote - US") == ["New York, NY", "Remote - US"]
    assert classify_title("Senior Technical Recruiter") == "People and Talent"
    assert classify_title("Staff Software Engineer") == "Engineering"


def test_greenhouse_nested_departments_use_top_level():
    import json

    data = {"departments": [
        {"id": 1, "name": "R&D", "parent_id": None, "jobs": []},
        {"id": 2, "name": "Platform", "parent_id": 1, "jobs": [
            {"id": 9, "title": "Engineer", "location": {"name": "Paris"}}]},
        {"id": 3, "name": "No Department", "parent_id": None, "jobs": [
            {"id": 9, "title": "Engineer", "location": {"name": "Paris"}}]}]}
    posts = parse_greenhouse(json.dumps(data))
    assert len(posts) == 1 and posts[0].team == "R&D"


def test_customer_stories_are_not_company_news():
    from account_research.research import news_sentences

    html = """<p>Gamma expands to US$100m ARR and 70 million users with Stripe.</p>
    <p>50% of Fortune 100 companies have used Stripe to grow and expand overseas.</p>
    <p>Stripe raised $694 million at a $50 billion valuation in March 2026.</p>"""
    found = news_sentences(html, "Stripe")
    assert [s for s, _ in found] == [
        "Stripe raised $694 million at a $50 billion valuation in March 2026."]


def test_date_only_from_sentence_or_nearby_label():
    from account_research.research import news_sentences

    html = """<div><p>Acme raised $10 million from investors in March 2026.</p>
    <p>Today we announced a Series B funding round with new investors.</p></div>
    <article><time datetime="2026-05-04">May 4</time>
    <p>We opened a new office in Dublin to support growth across Europe.</p></article>"""
    dates = dict(news_sentences(html, "Acme"))
    assert dates["Today we announced a Series B funding round with new investors."] is None
    assert dates["We opened a new office in Dublin to support growth across Europe."] == \
        "2026-05-04"


def test_sentences_about_people_are_dropped():
    from account_research.research import news_sentences

    html = """<p>Acme CEO Jane Doe joins a podcast to discuss how Acme raised $5 million.</p>
    <p>Acme opens a new office in Leeds as the team grows past 300 employees.</p>"""
    assert [s for s, _ in news_sentences(html, "Acme")] == [
        "Acme opens a new office in Leeds as the team grows past 300 employees."]
