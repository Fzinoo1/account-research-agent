# Writer: draft messages

Drafts for a person to review and edit. This tool never sends anything.

## Email A

_QA: PASS | 56 words | signals: roles, team-count, ats | writer: claude-sonnet-5-5_

**Subject:** 49 open roles on Ashby

Writer has 49 open roles on its Ashby job board, across 6 teams. Screening applicants against the criteria for each role takes recruiter time. Our software does that screening and books interviews with the applicants who match. Would it be useful to see how it could work alongside Ashby?

[Your name]

## Email B

_QA: PASS | 73 words | signals: team-1, roles, ats | writer: template_

**Subject:** Delivery & customer success hiring at Writer

16 of the 49 open roles at Writer are in Delivery & customer success. First screens for that many similar roles take a lot of recruiter time. We make AI recruiting software that screens applicants against your criteria and books interviews, so recruiters spend their time on shortlisted people. How much of your screening happens inside Ashby today? Open to a short call to compare notes?

[Your name]

## Email C

_QA: PASS | 62 words | signals: news-1 | writer: template_

**Subject:** Hiring plans at Writer

Your site says: "Generative AI startup WRITER raises $200M at a $1.9B valuation". News like that often comes with a hiring plan and a deadline. We make AI recruiting software that screens applicants against your criteria and books interviews, so recruiters spend their time on shortlisted people. If useful, I can send a short overview first.

[Your name]

## LinkedIn note

_QA: PASS | 31 words | signals: team-1, team-3 | writer: claude-sonnet-5-5_

Writer has 16 open roles in Delivery & customer success and 10 in Sales. I sell software that screens applicants against role criteria and books interviews. Would a short chat be useful?

## Writer log

- Claude draft B failed QA (generic: the opening sentence does not use a research signal); used template draft. Rejected text: "Hiring across four locations Writer's postings list four locations: San Francisco, London, New York City and Chicago. With 19 roles in San Francisco and 14 in London, interview scheduling can add up. Our software screens applicants against role criteria and books interviews for those who match. Open to a short call to see if it fits?  [Your name]"
- Claude draft C failed QA (generic: the opening sentence does not use a research signal); used template draft. Rejected text: "Screening applicants at Writer Writer's newsroom lists a $200M raise at a $1.9B valuation. Hiring at pace can mean a lot of applicants to review, and the Ashby board shows 49 open roles. Our software screens applicants against role criteria and books interviews. Would a short conversation be useful?  [Your name]"
