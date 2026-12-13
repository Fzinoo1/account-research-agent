import httpx

from account_research.fetch import Fetcher, snapshot_account
from account_research.models import Account

ROBOTS = "User-agent: *\nDisallow: /private\n"


def make_fetcher(routes, seen):
    def handler(request: httpx.Request):
        seen.append(str(request.url))
        body = routes.get(str(request.url))
        if body is None:
            return httpx.Response(404, text="nope")
        ctype = "application/json" if str(request.url).endswith("departments") else "text/html"
        return httpx.Response(200, text=body, headers={"content-type": ctype})

    client = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)
    return Fetcher(client=client, delay=0)


def test_disallowed_url_is_never_requested():
    seen = []
    f = make_fetcher({"https://acme.example/robots.txt": ROBOTS}, seen)
    rec, body = f.get("https://acme.example/private/page")
    assert body is None and rec["robots_allowed"] is False
    assert "https://acme.example/private/page" not in seen


def test_unreadable_robots_means_no_fetch():
    seen = []
    routes = {"https://acme.example/": "<html></html>"}

    def handler(request):
        seen.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(401)
        return httpx.Response(200, text=routes.get(str(request.url), ""))

    f = Fetcher(client=httpx.Client(transport=httpx.MockTransport(handler)), delay=0)
    rec, body = f.get("https://acme.example/")
    assert body is None and not rec["robots_allowed"]
    assert seen == ["https://acme.example/robots.txt"]


def test_snapshot_finds_careers_and_board(tmp_path):
    routes = {
        "https://acme.example/robots.txt": ROBOTS,
        "https://acme.example": '<a href="/careers">Careers</a><a href="/private">x</a>',
        "https://acme.example/careers":
            '<a href="https://job-boards.greenhouse.io/acme">Open roles</a>',
        "https://boards-api.greenhouse.io/robots.txt": "User-agent: *\nDisallow: /embed/\n",
        "https://boards-api.greenhouse.io/v1/boards/acme/departments":
            '{"departments": []}',
    }
    seen = []
    folder = snapshot_account(Account("Acme", "https://acme.example"), tmp_path,
                              make_fetcher(routes, seen))
    kinds = {p["kind"] for p in __import__("json").loads((folder / "index.json").read_text())
             ["pages"] if p.get("file")}
    assert {"home", "careers", "job_board"} <= kinds
    assert not any("/private" in u for u in seen)


def test_stored_pages_drop_scripts_but_keep_text_and_links():
    from account_research.fetch import reduce_for_storage

    html = (b'<html><script>var secret=1</script><p class="x">Acme raised money.</p>'
            b'<a href="/jobs" onclick="t()">Jobs</a><img src="a.png">'
            b'<a href="mailto:press@acme.example">Press: press@acme.example</a></html>')
    stored, ext = reduce_for_storage("about", html, "text/html")
    assert ext == ".html"
    assert b"secret" not in stored and b"img" not in stored and b"onclick" not in stored
    assert b"Acme raised money." in stored and b'href="/jobs"' in stored
    assert b"@" not in stored


def test_ashby_board_stored_as_json_and_still_parses():
    import json

    from account_research.ats import parse_ashby
    from account_research.fetch import reduce_for_storage

    board = {"teams": [{"id": "t", "name": "Sales", "parentTeamId": None}],
             "jobPostings": [{"title": "AE", "teamId": "t", "locationName": "London"}]}
    page = f"<script>window.__appData = {json.dumps({'jobBoard': board})};</script>".encode()
    stored, ext = reduce_for_storage("job_board", page, "text/html")
    assert ext == ".json"
    assert [(p.title, p.team, p.location) for p in parse_ashby(stored.decode())] == [
        ("AE", "Sales", "London")]
