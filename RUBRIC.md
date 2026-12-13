# Scoring rubric

Generated from `account_research/score.py` by `python -m account_research rubric`.
A test fails if this file and the code disagree.

The seller offers AI recruiting software. An account is a good **fit** when its hiring is
large and complex enough that recruiters are stretched. The **timing** is good when there is
a visible reason to reach out now.

## Fit (max 50)

| Criterion | Points | Why it matters |
|---|---|---|
| Open roles on the public job board | 200+ = 25; 100+ = 20; 50+ = 15; 20+ = 10; 5+ = 5; 0+ = 0; unknown = 0 | Volume is the main driver of recruiter workload |
| Teams hiring | 5+ = 10; 3+ = 6; 1+ = 2; 0+ = 0 | Many teams means many hiring managers and role types |
| Distinct locations | 5+ = 10; 2+ = 5; 1+ = 2; 0+ = 0 | Multi-site hiring adds scheduling and compliance work |
| ATS visible on careers page | 5 | The integration path is known before the first call |

## Timing (max 50)

| Criterion | Points | Why it matters |
|---|---|---|
| Growth or funding news | dated within 365 days of snapshot = 20; older or undated = 8; none = 0 | New money or expansion usually means a hiring plan |
| Open recruiting or talent roles | 15 | The talent team itself is growing or stretched |
| Share of postings first published in the 30 days before the snapshot | 30%+ = 15; 10%+ = 8; 0%+ = 0; dates unavailable = 0 | Shows hiring is active now, not stale |

## Grade

Total = fit + timing. A = 70+; B = 45+; C = 0+.
Ranking: total, then timing, then company name.

Every score line in a brief carries the number or quote it used.
