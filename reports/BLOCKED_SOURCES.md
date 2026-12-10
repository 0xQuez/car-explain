# Blocked sources — handoff list

Every URL below returned **HTTP 403 with a Cloudflare challenge or CAPTCHA**, in both the
cloud browser and the user's real Chrome profile. The block is on the machine/IP, not the
request, so a different machine should pass.

Checked 19 Nov 2026. Re-verify status before fetching.

## A. Blocked — needs a different machine

| # | Domain | URL | System | What it unlocks |
|---|---|---|---|---|
| 1 | counterman.com | https://www.counterman.com/constant-velocity-joints-smooth-operators/ | drivetrain | CV joint operation, trade-level |
| 2 | counterman.com | https://www.counterman.com/an-in-depth-look-at-cv-axles/ | drivetrain | CV axle construction |
| 3 | counterman.com | https://www.counterman.com/?s=brake | brakes | brake article index |
| 4 | tomorrowstechnician.com | https://www.tomorrowstechnician.com/how-do-different-transfer-cases-work | drivetrain | transfer case types |
| 5 | tomorrowstechnician.com | https://www.tomorrowstechnician.com/?s=brake | brakes | brake article index |
| 6 | ricksfreeautorepairadvice.com | https://ricksfreeautorepairadvice.com/what-is-a-cv-joint-and-how-does-it-work/ | drivetrain | CV joint explained plainly |
| 7 | ricksfreeautorepairadvice.com | https://ricksfreeautorepairadvice.com/?s=brake | brakes | brake article index |
| 8 | autozone.com | https://www.autozone.com/diy/drivetrain/what-is-a-transfer-case | drivetrain | transfer case, consumer level |
| 9 | autozone.com | https://www.autozone.com/diy/brakes | brakes | full brake DIY section |
| 10 | brakeandfrontend.com | https://www.brakeandfrontend.com/ | brakes | trade magazine, brake service |

Three of these are index pages (3, 5, 7, 10). Fetch the index, then take the 4–6 most
relevant article links from it. Do not fetch more than that per system; we want range,
not volume.

## B. Not blocked, but missed on the first pass

| Domain | Status | Action |
|---|---|---|
| generaltruckparts.com | **200, 3.6 MB PDF, 114 pages** | **Ingested** — Dana Differentials Manual, 25,252 words |
| globaldifferentialsupply.com | **200, 2.1 MB PDF, 47 pages** | **Ingested** — Dana/Spicer AXSM-0020, 8,759 words |
| haynes.com | 200, accessible | Find brake article URLs via site search |
| auto.howstuffworks.com | 202, 0 bytes | JS/headless detection. Try print view or a real browser |
| popularmechanics.com | 404 on the known path | Article moved; find the current URL |
| scribd.com | 200 but 3 KB shell | Paywalled; skip |

## C. Return format

One JSONL row per page:

```json
{"url": "...", "host": "...", "title": "...", "system": "brakes",
 "words": 1420, "text_path": "/abs/path.txt", "http_status": 200,
 "license_note": "© Counterman, all rights reserved", "fetched_at": "2026-11-20"}
```

## D. Acceptance rules

A row is only usable when all four hold:

1. `http_status` is 200.
2. Body text is **at least 600 words** after stripping navigation and scripts.
3. The text does **not** contain `Just a moment`, `Attention Required`, `Enable JavaScript`,
   or `Verify you are human`.
4. The URL is unique against `kb/reference/manifest.jsonl`.

Reject and report anything that fails, rather than saving a challenge page as content.
A saved challenge page is worse than a gap: it looks like data and teaches nothing.

## E. Priority

| System | Current corroboration | Why it matters |
|---|---:|---|
| Brakes | 48.9 C | weakest system in the corpus |
| Wheels and tyres | 57.5 C | second weakest; tyre construction is thin |
| Body and safety | 63.3 C | HVAC and crash structure covered by few publishers |
| Drivetrain | 62.8 C | now has Dana manuals, could reach B with 2 more publishers |

## F. What each domain is worth

- **counterman.com** — trade-level parts explanation. Best single source for brakes and
  drivetrains that is not already in the corpus.
- **tomorrowstechnician.com** — same publisher family, classroom-facing. Good for
  "how it fails" content, which the corpus answers worst.
- **ricksfreeautorepairadvice.com** — plain-language explanations, closest in register to
  the app's voice.
- **autozone.com/diy** — consumer explanations with diagrams. Diagram value as high as text.
- **brakeandfrontend.com** — workshop practice, rotor and pad service detail.
