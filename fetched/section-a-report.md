# Section A fetch report

Date: 2026-12-01 (America/New_York). Fetched from this box with curl and a normal Chrome user agent. No captcha solving, no challenge cookies, no proxies, no stealth tools. Firecrawl was not used: eight of the ten seed URLs loaded over plain HTTP, and the two AutoZone failures were DataDome/CAPTCHA pages, which I treated as rejections rather than something to get around.

Handoff list copied to `/workspace/car-rag-research/blocked-sources-handoff.md`.

## Counts

- **Usable: 12** (all HTTP 200, body ≥ 600 words after stripping, no banned challenge phrases)
- **Rejected: 24** (6 of the 10 seed URLs, plus 18 articles taken from the index pages)
- Body text saved only for the 12 usable rows, under `/workspace/car-rag-research/fetched/<host>/<slug>.txt`
- Outputs: `fetched/section-a.jsonl`, `fetched/section-a-rejected.jsonl`

## Manifest / dedupe

**`kb/reference/manifest.jsonl` was not found.** Searched `/workspace` and `/home/box`. The only manifest on the box is the earlier Wikipedia-heavy corpus at `/workspace/car-rag-research/prior/car-explain/kb/manifest.jsonl` (247 rows). That is not the path named in the rules, so **dedupe is unchecked**. Every usable row has `manifest_checked=false`. (None of the Section A URLs appear in that older manifest either, but that was not used as the uniqueness check.)

## License notes (restricted tier)

- **counterman.com, tomorrowstechnician.com, brakeandfrontend.com:** Footer on each article: “Copyright Babcox Media Inc. All rights reserved.” [Babcox Terms of Use](https://babcox.com/terms-of-use/) (loaded 200) says sites of all Babcox brands are published, owned, and operated by Babcox Media, and that website content may not be copied, reproduced, or distributed except as the terms allow. License note used: `© [Brand] (Babcox Media Inc.), all rights reserved`.
- **ricksfreeautorepairadvice.com:** Footer: “© [year] Ricks Free Auto Repair Advice” / “© [year] Rick Muscoplat.” License note used: `© Rick Muscoplat / Ricks Free Auto Repair Advice, all rights reserved`.
- These are all-rights-reserved, restricted-tier sources. Text is saved only in this private workspace path, not as something to put in a public repo.

## Per-domain outcome

### counterman.com — 2 usable, 6 rejected
Plain HTTP worked (200). The two seed drivetrain articles are usable (CV joints, 1,495 words; CV axles, 1,415 words). The brake search index loaded, but Counterman search mostly returns short product/news blurbs. Of five article links fetched from it (under the cap of six): three were teasers under 600 words (65–268 words), one was a 22-word webinar landing page, and “What Killed the Cat?” was 600 words but is about catalytic converters, not brakes, so it was rejected as off-topic. No usable brake article from that index.

### tomorrowstechnician.com — 2 usable, 6 rejected
Plain HTTP worked (200). The seed transfer-case article is usable (1,673 words). The brake search index loaded. One of six article links is usable: “Reading Brake Pad and Rotor Wear: A Diagnostic Guide” (1,386 words). The other five are short (65–365 words). Several read like brief sister-site or teaser pieces, not full articles.

### ricksfreeautorepairadvice.com — 6 usable, 2 rejected
Plain HTTP worked (200). This was the most productive domain. The seed CV-joint article is usable (1,108 words). The brake search index loaded and had real article links. Five of six fetched articles are usable (electronic parking brakes, warped rotors, pad quality, brake noise, pad imprint vs cracked rotor), 838–1,950 words. The sixth, “How to inspect your brakes,” is a real ~1,680-word article but was **rejected** because the body contains the banned substring “attention required” (case-insensitive). It is not a bot wall; it appears in a pad-thickness table as “Immediate attention required.” The rule is a substring match, so the page was not saved.

The search index page itself had 1,019 words after stripping, but that text is aggregated result snippets, not a standalone article, so it was rejected.

### autozone.com — 0 usable, 2 rejected
Both seed URLs returned **HTTP 403** (853-byte DataDome challenge: “Please enable JS and disable any ad blocker,” scripts pointing at `captcha-delivery.com`). Treated as a rejection. Did not try to bypass it.

### brakeandfrontend.com — 2 usable, 8 rejected
The homepage loaded (200) but has no article body after stripping chrome (0 words); rejected as an index. From the homepage I fetched six candidate links (the cap). Only one was both on-topic and long enough: “Understanding Brake Pad Wear Sensors for European Imports” (890 words). “The Downside of Regenerative Braking” was on-topic but short (432 words). The other four were off-topic for a brakes/drivetrain how-it-works brief (ADAS calibration, short; winter inspection; seized wheel bearing; suspension misdiagnosis), even when they were long, so they were rejected.

Because the homepage was thin on long brake explainers, I also loaded the site search `?s=brake` and fetched three more how-it-works/how-it-fails links: traction-control/AWD (usable, 601 words, just over the floor), thin brake fluid (194 words, rejected), and a Buick Encore parking-brake job (374 words, rejected). That is three over the “six per index” cap if you count only the homepage; they are listed separately in the rejected/usable files and noted here.

## Rejection reasons (24)

| Reason | Count |
|---|---:|
| Body under 600 words after stripping | 11 |
| Off-topic for the brakes/drivetrain index | 4 |
| Index/search/homepage, not a standalone article | 4 |
| HTTP 403 + CAPTCHA/challenge (AutoZone) | 2 |
| Banned substring “attention required” (table wording, not a bot wall) | 1 |
| Webinar landing page, not an article | 1 |
| Off-topic or too thin (ADAS calibration, 206 words) | 1 |

The “off-topic or too thin” ADAS row is also under 600 words; it is counted once in the 24, in that last bucket as written in the rejected file.

## Seed URL scorecard (the original 10)

| # | URL | Result |
|---|---|---|
| 1 | counterman.com CV joints | **Usable** (1,495) |
| 2 | counterman.com CV axles | **Usable** (1,415) |
| 3 | counterman.com `?s=brake` | Rejected (index, 309 words); used to pick article links |
| 4 | tomorrowstechnician.com transfer cases | **Usable** (1,673) |
| 5 | tomorrowstechnician.com `?s=brake` | Rejected (index, 314 words); used to pick article links |
| 6 | ricksfreeautorepairadvice.com CV joint | **Usable** (1,108) |
| 7 | ricksfreeautorepairadvice.com `?s=brake` | Rejected (index snippets, 1,019 words); used to pick article links |
| 8 | autozone.com transfer case | Rejected (403, CAPTCHA) |
| 9 | autozone.com `/diy/brakes` | Rejected (403, CAPTCHA) |
| 10 | brakeandfrontend.com homepage | Rejected (no article body); used to pick article links |

## File paths

- `/workspace/car-rag-research/blocked-sources-handoff.md`
- `/workspace/car-rag-research/fetched/section-a.jsonl`
- `/workspace/car-rag-research/fetched/section-a-rejected.jsonl`
- `/workspace/car-rag-research/fetched/section-a-report.md`
- Usable bodies: `/workspace/car-rag-research/fetched/{counterman.com,tomorrowstechnician.com,ricksfreeautorepairadvice.com,brakeandfrontend.com}/*.txt` (12 files)
