# SPEC: account-research-agent

## Purpose

A command-line tool for a Sales Development Representative (SDR) who sells AI recruiting
software. Given a company name and website, it reads a small set of public company pages and
produces:

1. a one-page account brief, and
2. draft first-touch messages (three short emails and one LinkedIn note).

The tool only drafts. It never sends email, never posts, and has no code path that could.
A person reviews every draft.

## Non-goals

- No LinkedIn scraping, no contact discovery, no email finding.
- No personal data about individuals. Buyer personas are job titles only.
- No CRM integration, no sequencing, no sending.

## Inputs

`accounts.csv` with columns:

| column | required | meaning |
|---|---|---|
| `name` | yes | Company name as it should appear in drafts |
| `website` | yes | Root URL, e.g. `https://stripe.com` |
| `careers_url` | no | Override when the careers page is not at a standard path |

## Pipeline

```
accounts.csv
   -> fetch      (online only: robots.txt check, polite fetch, save snapshot)
   -> research   (parse snapshots into Signals, each with evidence)
   -> score      (rubric -> fit points, timing points, grade A/B/C, reasons)
   -> brief      (one Markdown page per account)
   -> messages   (3 emails + 1 LinkedIn note per account)
   -> qa         (fail generic, unsupported or over-length drafts)
   -> output     (ranked CSV, briefs/, messages/)
```

### 1. Fetch (`fetch.py`)

- Candidate pages per account: careers (`/careers`, `/jobs`, `/careers/`, or `careers_url`),
  about (`/about`, `/company`, `/about-us`), press or blog (`/newsroom`, `/press`, `/news`,
  `/blog`). First one that returns HTML wins for each kind.
- Before every request: read `robots.txt` for that host with `urllib.robotparser` and skip
  any disallowed URL. The skip is recorded in the snapshot index, never silently dropped.
- Identifies itself with a descriptive User-Agent that names the project repository.
- One request per second per host, 15 second timeout, no retries beyond one.
- Applicant tracking system (ATS) detection: links on the careers page (or on at most two
  job listing pages it links to) that point at a known ATS host (Greenhouse, Lever, Ashby,
  Workday, SmartRecruiters, Workable, Teamtailor, Personio, Recruitee, BambooHR, iCIMS,
  Jobvite, Gem). Links written into the page's embedded data count, because many careers
  pages are built in JavaScript and keep their job links there. If the ATS is Greenhouse, Lever or Ashby
  and the board name is visible in the link, the tool also reads that board's **public job
  board feed** (the same listing the company publishes on its careers page, in JSON form),
  again only if that host's robots.txt allows it. This is how open roles, teams and locations
  are counted. Without a visible board link, the role count is reported as unknown.
- Every response is saved under `snapshots/<account-slug>/` with an `index.json` recording
  URL, fetch time (UTC), HTTP status, content type, robots decision and file name.
- Stored copies are reduced: HTML keeps visible text and links only (no scripts, styles or
  images), email addresses are replaced with `[email removed]`, and an Ashby board keeps only
  its job data as JSON.

### 2. Research (`research.py`)

Offline by design: it reads only snapshots, so tests and CI need no network.

Each extracted item is a `Signal`:

```
id, kind, value, evidence (verbatim quote or count description), source_url
```

Kinds:

- `open_roles`: count of postings on the public board feed.
- `team`: team name and count, from the posting's department, or from a keyword map over
  the job title when no department is given (Engineering, Sales, Marketing, Product, Design,
  Data, Customer, Operations, People and Talent, Finance, Legal, Security, Research).
- `location`: location name and count (top locations).
- `recent_postings`: postings first published or updated in the 30 days before the snapshot,
  when the feed exposes a date.
- `recruiting_roles`: open roles that are themselves recruiting or talent roles.
- `growth_news`: a sentence from the about, press or blog page that mentions funding,
  a named round, valuation, acquisition, new office, expansion or headcount, kept verbatim,
  with a date if one is present in the sentence or its heading. The company (or "we") must
  be the subject, so customer stories are skipped, and sentences about a named person
  (CEO, founder, quotes, interviews) are dropped so no names of individuals are kept.
- `ats`: detected ATS vendor and the link it was seen in.

Nothing is inferred beyond what the page text or feed says. No LLM is used for extraction.

### 3. Score (`score.py`)

Explicit rubric, 100 points, documented in `RUBRIC.md` and implemented as data in code so
the two cannot drift (a test checks this).

**Fit (max 50): is this a company whose hiring is big and complex enough to need AI
recruiting software?**

| criterion | points |
|---|---|
| Open roles: 200+ / 100-199 / 50-99 / 20-49 / 5-19 / under 5 or unknown | 25 / 20 / 15 / 10 / 5 / 0 |
| Teams hiring: 5+ / 3-4 / 1-2 | 10 / 6 / 2 |
| Distinct locations: 5+ / 2-4 / 1 | 10 / 5 / 2 |
| ATS visible (integration path is known) | 5 |

**Timing (max 50): is there a reason to reach out now?**

| criterion | points |
|---|---|
| Growth or funding news dated within 12 months of the snapshot / present but older or undated / none | 20 / 8 / 0 |
| Company is hiring recruiting or talent roles (team is scaling or stretched) | 15 |
| Share of postings published in last 30 days: 30%+ / 10-29% / under 10% or unknown | 15 / 8 / 0 |

**Grade:** A = 70+, B = 45-69, C = under 45. Every component carries a one-line reason that
quotes the number or evidence it used. Ties in the ranked list break on timing, then name.

### 4. Brief (`brief.py`)

One Markdown page per account:

- header: company, website, grade, fit and timing points, snapshot date
- signals table with source links
- score breakdown with reasons
- likely buyer roles (job titles only), chosen by size: e.g. VP Talent Acquisition,
  Head of Recruiting Operations, Director of Technical Recruiting for large hiring volume;
  Head of Talent, VP People for smaller teams
- likely pain, derived from rules over signals, each pain line naming the signal it rests on
- two questions for a first call, tied to signals

### 5. Messages (`messages.py`)

Per account: three email variants (A: hiring volume, B: team or location, C: timing or news)
and one LinkedIn note. Rules:

- opens with a specific signal from the research
- under 90 words (LinkedIn note under 60, also under 90)
- plain English, no hype words, no fake familiarity, no em dashes
- each draft records the Signal ids it uses

Two writers share one interface:

- **Template writer** (default, offline, deterministic): fills plain templates from Signals.
- **Claude writer** (when `ANTHROPIC_API_KEY` is set in `.env` and `--llm` is passed): calls
  `claude-sonnet-5-5` with the account's Signals and asks for JSON drafts that cite Signal ids.
  No temperature is set. There is no refusal fallback: if the model declines (stop reason
  `refusal`), the request is not retried on another model; the decline is logged and that
  account keeps its template drafts. Output still goes through the same QA, and any draft that fails is replaced by the template draft; the
  failure and the rejected text are logged. Each draft records its writer (the model named
  in the response, or `template`). With `--llm` the template drafts are also written to
  `messages_template/` for comparison.

### 6. Quality check (`qa.py`)

A draft fails if any of these is true:

1. **Too long:** word count 90 or more (LinkedIn note: 60 or more).
2. **Generic:** it contains no account-specific fact, i.e. none of the cited Signal values
   (a number, team, location, ATS name or news phrase) appears in the text. The company name
   alone does not count.
3. **Unsupported claim:** it cites a Signal id that does not exist; or it contains a number
   that does not appear in the account's research; or it names an ATS vendor or funding round
   the research did not find.
4. **Style:** it contains an em dash, a hype word from a fixed list, or a fake-familiarity
   phrase from a fixed list ("hope you're well", "loved your post", "as we discussed", ...).

QA runs inside the pipeline (failing drafts are never written as passing) and in pytest,
including tests that feed it deliberately bad drafts.

### 7. Output

`sample_output/`:

- `accounts_ranked.csv`: rank, company, grade, total, fit, timing, open roles, top teams,
  ATS, top reason
- `briefs/<slug>.md`: 20 briefs
- `messages/<slug>.md`: drafts with QA status for each (in the committed sample, written by
  the Claude writer)
- `messages_template/<slug>.md`: the template drafts, written only with `--llm`
- `drafts.json`: the text of every draft in `messages/`, so tests can re-run QA on Claude's
  drafts offline
- `qa_report.json`: every check result

## Offline mode and tests

- `snapshots/` holds the saved pages for the 20 sample accounts.
- `--offline` (default for `run`) never opens a network connection.
- `tests/` use the snapshots plus small hand-made fixtures. The Claude writer is tested with
  a fake client; no test needs a key or network.

## Tooling

Python 3.9+, `httpx`, `beautifulsoup4`, `anthropic`, `python-dotenv`. `pytest`, `ruff`.
GitHub Actions runs ruff and pytest on 3.10 and 3.13 (3.9 is tested locally).

## Known limits (to be repeated in README)

- Role counts depend on a visible Greenhouse, Lever or Ashby board link; other ATSs are
  detected but not counted.
- Many careers pages are built in JavaScript; the tool does not run JavaScript, so some
  links are invisible to it.
- Growth news extraction is keyword based and can miss news or pick an old item.
- Snapshots age. Scores are only as fresh as the snapshot date.
