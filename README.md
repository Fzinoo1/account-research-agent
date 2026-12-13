# account-research-agent

A command-line tool for a Sales Development Representative (SDR) who sells AI recruiting
software. Give it a company name and website. It reads a handful of the company's public web
pages, pulls out hiring signals, scores the account, and writes:

- a one-page account brief, and
- three short first emails and one LinkedIn note, each opening with a fact from the research.

It only drafts. It never sends anything, and there is no code in it that could. A person reads
and edits every draft before it goes anywhere.

The design is written up in [SPEC.md](SPEC.md). The scoring rubric is in
[RUBRIC.md](RUBRIC.md).

## What it does

1. **Fetch** (the only step that uses the network). For each company it reads the home page,
   then the careers, about, and press or blog pages. It checks `robots.txt` before every
   request and skips anything it is not allowed to read. It identifies itself with a
   User-Agent that names this repository, and waits at least a second between requests to
   the same site. Every page is saved to `snapshots/` with the time it was fetched.
2. **Research** (offline). It reads the snapshots and extracts signals, each with the quote or
   count it rests on and a link to the source:
   - the applicant tracking system (ATS), if the careers page links to one
   - the number of open roles, read from the public job board the careers page links to
     (Greenhouse, Lever or Ashby)
   - which teams are hiring and where
   - how many roles were posted in the last 30 days, where the board gives dates
   - whether the company is hiring recruiters itself
   - growth or funding news from the about, press or blog pages, quoted word for word
3. **Score.** A fixed rubric gives up to 50 points for fit and 50 for timing, then a grade:
   A (70 or more), B (45 to 69) or C (under 45). Every line of the score says which number
   or quote it used.
4. **Brief.** One Markdown page per account: signals, score, likely buyer roles (job titles
   only), likely pain, and two questions worth asking on a first call.
5. **Messages.** Three emails and one LinkedIn note per account, under 90 words, in plain
   English.
6. **Quality check.** Every draft is checked. It fails if it:
   - is 90 words or longer (the LinkedIn note: 60 or longer)
   - contains no account-specific fact, or does not open with one
   - contains a number that is not in the research, names an ATS or funding round the
     research did not find, mentions funding when no funding news was found, or cites a
     signal that does not exist
   - uses an em dash, a hype word, or fake familiarity such as "hope you're well"

   The check runs in the pipeline and in the test suite, which also feeds it deliberately
   bad drafts to prove it catches them.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Offline: build briefs and template drafts from the saved snapshots. No network, no key.
python -m account_research run --snapshots snapshots --out output

# Online: research one company from scratch.
python -m account_research one --name "Example Ltd" --website https://example.com

# Online: refresh snapshots for every company in accounts.csv.
python -m account_research fetch --accounts accounts.csv --snapshots snapshots

# Tests and lint
pytest
ruff check .
```

### Optional: drafting with Claude

By default the messages come from plain templates, so the output is the same every time and
needs no key. To have Claude write the drafts instead, put a key in `.env`:

```
ANTHROPIC_API_KEY=your-key
```

and add `--llm` to `run` or `one`. The tool then calls `claude-sonnet-5-5` with only the
account's extracted signals (never the raw pages) and does not set a temperature. There is
no refusal fallback: if Claude declines a request, the tool does not retry it on another
model. It logs the decline in that account's messages file, skips the Claude writer for that
account and keeps the template drafts. Every draft Claude returns still goes through the same quality check. A draft that fails is
replaced by the template draft, and the messages file records why, with the rejected text.
Each draft is labelled with the writer that produced it: the model named in the response,
or `template`. With `--llm`, the template drafts are also written to `messages_template/` so the
two can be compared.

Claude's drafts change from run to run, so an `--llm` run cannot be reproduced exactly.

## Sample output

`sample_output/` holds a run on 20 well-known, fast-growing technology companies, using
snapshots of their public pages taken on 2026-12-13 (kept in `snapshots/`):

- `accounts_ranked.csv`: the ranked account list
- `briefs/`: one brief per company
- `messages/`: three emails and a LinkedIn note per company, drafted by `claude-sonnet-5-5`,
  each with its QA result
- `messages_template/`: the template writer's drafts for the same accounts, for comparison
- `drafts.json`: the text of every draft in `messages/`, with its writer and the writer log
- `qa_report.json`: every QA result; `research.json`: every signal and score line

Claude declined none of the 20 requests. It wrote 70 of the 80 drafts in `messages/`. The
other 10 failed the quality check and were replaced by the template draft: 4 for Stripe, 2
for Airwallex, and 1 each for Vercel, Runway, Writer and Linear. The rejected text is shown at the end of each company's messages file. All 80
drafts in `messages/` and all 80 in `messages_template/` pass the check.

The tests cover both sets without a network or key. The template drafts, briefs, ranking and
research must match what the offline pipeline produces, byte for byte. The Claude drafts
cannot be regenerated offline, so the tests load them from `drafts.json`, run the quality
check on each one against research rebuilt from the snapshots, and confirm the Markdown files
show exactly those drafts.

How the 20 were chosen: the tool was run on 44 candidates. 17 of the 20 are companies whose
careers pages link to a readable Greenhouse or Ashby board. Stripe, Retool and Airwallex are
included on purpose to show what happens when the board cannot be read: their open roles show
as unknown and they score low on fit, which says more about the tool's reach than about the
companies. Of the 24 left out, 21 had no readable board, two (Revolut and Perplexity) refused
requests from this tool with HTTP 403, and one (Zapier) listed only 6 roles.

| Rank | Company | Grade | Fit | Timing | Open roles | ATS |
|---|---|---|---|---|---|---|
| 1 | Anthropic | A | 50 | 23 | 718 | Greenhouse |
| 2 | Figma | B | 45 | 23 | 147 | Greenhouse |
| 3 | Ramp | B | 45 | 23 | 185 | Ashby |
| 4 | Mistral AI | B | 50 | 15 | 291 | Ashby |
| 5 | OpenAI | B | 50 | 15 | 904 | Ashby |
| 6 | Sierra | B | 50 | 15 | 201 | Ashby |
| 7 | Scale AI | B | 41 | 23 | 162 | Greenhouse |
| 8 | Supabase | B | 40 | 23 | 80 | Ashby |
| 9 | Vercel | B | 40 | 23 | 77 | Greenhouse |
| 10 | Cohere | B | 45 | 15 | 117 | Ashby |
| 11 | Notion | B | 45 | 15 | 172 | Ashby |
| 12 | Clay | B | 35 | 23 | 57 | Ashby |
| 13 | Monzo | B | 36 | 15 | 65 | Greenhouse |
| 14 | Runway | B | 35 | 15 | 39 | Ashby |
| 15 | Replit | C | 35 | 8 | 36 | Ashby |
| 16 | Writer | C | 30 | 8 | 49 | Ashby |
| 17 | Linear | C | 31 | 0 | 30 | Ashby |
| 18 | Airwallex | C | 0 | 20 | unknown | not visible |
| 19 | Stripe | C | 0 | 8 | unknown | not visible |
| 20 | Retool | C | 5 | 0 | unknown | Gem |

Note that the ranking reflects only what the public pages showed on the snapshot date. For
example, no dated funding news was found for most of the top accounts, so they lost timing
points that a person with more context would give them.

## My picks

`sample_output/my-picks/` holds five of the generated emails as I rewrote them by hand, for
Anthropic, Monzo, Ramp, Clay and Notion. Each file shows my version next to the generated
email it replaces, with a one-line note on what I changed and why, and the quality check's
result for both. My text is stored exactly as written in `picks.json`, with `[first name]`
left as a placeholder.

All five pass. Three were revised after review, and the notes for Monzo and Notion record why:

- Monzo: the first version placed the new roles in London, Barcelona and Dublin, but those
  cities come from all 65 roles, not the 22 new ones. The phrase was removed.
- Notion: the first version called Singapore and Tokyo new regions, which the research does
  not say. The paragraph was rewritten.
- Anthropic: the first version failed the check because "Worth 15 minutes?" contains the
  number 15, which is not in the research. The check treats every number as a claim about
  the company, so a meeting length counts too. It now reads "Worth a short call?".

To re-run the check on the picks: `python -m account_research picks`.

## Rules the tool follows

- Public company web pages only. Before every request it reads `robots.txt` for that site
  and obeys it. If `robots.txt` cannot be read because the site refuses access, it does not
  fetch from that site.
- It never visits LinkedIn.
- It collects no names, email addresses or other personal data. Buyer personas are job
  titles. The briefs and drafts are about companies, not people.
- It never sends anything. The emails are signed `[Your name]` for the SDR to fill in.
- News sentences that mention a named role such as CEO or founder, or that quote someone,
  are dropped so that the research holds no names of individuals.

## Limits

- **Role counts need a readable board.** Open roles, teams and locations are only counted
  when the careers page links to a Greenhouse, Lever or Ashby board. Other ATSs (Workday,
  SmartRecruiters and so on) are detected and named but not counted. Companies that run
  their own job pages show "unknown" for open roles, and score lower on fit than they
  probably should.
- **No JavaScript.** The fetcher does not run JavaScript. It does look for ATS links written
  into a page's embedded data, but a careers page that loads its jobs later in the browser
  can still hide its ATS.
- **Some sites refuse automated requests.** A site that returns 403 to an honest User-Agent
  gets no research. The tool does not disguise itself as a browser.
- **News extraction is keyword based.** It looks for sentences that mention funding, rounds,
  valuation, acquisitions, expansion or headcount and that refer to the company. It can pick
  up an old item, miss news that is phrased differently, or miss news that only appears on a
  separate press site. Dates come from the sentence or its heading, so many items are
  undated and score as "older or undated".
- **Team names are the company's own.** Departments come straight from the job board, so one
  company's "R&D" is another's "Engineering". They are not normalised across companies.
- **Locations are counted as written.** A posting listed as "Cardiff, London or Remote (UK)"
  counts as one location string, separate from "London". Location counts can run high.
- **Snapshots are reduced copies.** To keep the repository small and avoid republishing
  site code, a snapshot keeps a page's visible text and links only (scripts, styles and
  images are removed) and an Ashby board's job data only. When the sample was built, the full
  pages and the reduced copies gave identical output.
- **Snapshots age.** Every score is only as fresh as its snapshot date, shown on each brief.
  Re-run `fetch` before using the output for real outreach.
- **The rubric is a starting point.** The weights are a reasoned guess at what makes an
  account worth an SDR's time for AI recruiting software. They have not been tested against
  real win rates.
- **Pain and questions are hypotheses.** They come from rules over the signals, not from
  anything the company has said about its problems. Treat them as things to ask about.
- **The quality check is mechanical.** It catches missing facts, unsupported numbers, wrong
  vendor or round names, length and banned phrases. It cannot judge tone, and a sentence
  can still be misleading without breaking a rule. In the sample, one Scale AI draft passed
  but misreads the job title "Growth Recruiter, High Volume - Contract" as "a Growth
  Recruiter on a high volume contract". A person still needs to read every draft.
- **The quality check also rejects some good drafts.** It matches the research word for word,
  so a fair paraphrase can fail. Of the 10 Claude drafts it rejected in the sample, most
  stated a real fact in different words: "three" or "one" written out instead of the
  number, "$200M" for "$200 million", or a reworded Stripe or Airwallex news item. One Linear
  draft failed the funding rule only because "first-round screening" contains the word
  "round". One Airwallex draft failed for "unlock", a word taken from Airwallex's own news. The check is built to reject in doubt, so these drafts fall back to
  the template rather than going out unchecked.

## Project layout

```
account_research/
  fetch.py      robots.txt-aware fetcher, writes snapshots (only network code)
  ats.py        ATS detection and job board parsing
  research.py   snapshots -> signals with evidence
  score.py      rubric (RUBRIC.md is generated from it)
  brief.py      one-page brief, buyer roles, pain, questions
  messages.py   template writer
  llm.py        optional Claude writer (claude-sonnet-5-5)
  qa.py         quality check
  pipeline.py   runs the steps and writes the output folder
  picks.py      hand-edited emails beside the generated ones, with QA
snapshots/      saved public pages for the 20 sample accounts
sample_output/  ranked CSV, briefs, Claude and template drafts, QA report, my-picks/
tests/          pytest suite, runs offline
```

## Licence

MIT. See [LICENSE](LICENSE).
