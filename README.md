# car-explain — knowledge base for a 3D "how a car works" app

Version 1 target: **one** generic front-engine, front-wheel-drive petrol sedan
(2020 Toyota Corolla class), dissectable down to individual parts. A companion
agent answers questions about whatever the user clicks.

This repository holds the **knowledge base and its pipeline**. It does not hold
the 3D app. The KB is built first, measured honestly, and only then used to
scope the app.

```
car-explain/
├── pipeline/            # deterministic, re-runnable stages
│   ├── taxonomy.json    # the 12 systems + 60 parts the app will expose
│   ├── curated_sources.json
│   ├── drop_list.json   # auditable rejects
│   ├── common.py
│   ├── 01_discover.py      # search + candidate collection
│   ├── 01b_filter.py       # relevance + homonym gate
│   ├── 02_harvest.py       # fetch -> immutable raw lake + manifest
│   ├── 02b_ingest_extra.py # ingest agent-proposed sources (re-verified)
│   ├── 03_chunk.py         # heading-aware chunks
│   ├── 04_index.py         # SQLite FTS5 BM25 index
│   └── 05_review.py        # integrity + coverage + confidence grades
├── kb/
│   ├── raw/             # plain text, hash-locked
│   ├── assets/          # diagrams
│   ├── manifest.jsonl   # one row per document: url, licence, publisher, sha256
│   ├── chunks/chunks.jsonl
│   └── index.sqlite
└── reports/             # kb_review.json + PM review
```

## Licence policy

Only material that can ship in a public app:

| Class | Meaning | Sources used |
|---|---|---|
| `public-domain` | U.S. federal work, or expired copyright | DOE, EPA, NHTSA, NASA |
| `cc-by-sa` | Attribution + share-alike | Wikipedia text, Wikimedia Commons |
| `cc-by` / `cc0` | Attribution / no restriction | OpenStax, some Commons files |

Anything `all-rights-reserved`, `fair-use`, or `unknown` is refused by the
ingester. `05_review.py` fails the run if a non-open licence reaches the
manifest. Wikipedia text is CC BY-SA 4.0: the app must show the attribution
string stored on every chunk, and the app's own text framing must not be
presented as CC BY-SA.

## Retrieval contract

Each chunk in `kb/chunks/chunks.jsonl`:

```json
{
  "chunk_id": "wiki-1234#00042",
  "doc_id": "wiki-1234",
  "title": "Torque converter",
  "url": "https://en.wikipedia.org/wiki/Torque_converter",
  "publisher": "Wikimedia Foundation",
  "license": "cc-by-sa",
  "attribution": "Wikipedia contributors, ...",
  "system": "transmission",
  "all_systems": ["transmission"],
  "components": ["torque-converter"],
  "heading": "Function > Efficiency and torque multiplication",
  "text": "...",
  "chars": 1055
}
```

Chunks never cross a section boundary. The `heading` path is what lets the
companion agent say *where* in the source a statement comes from.

v1 retrieval: `pipeline/04_index.py` (BM25 over SQLite FTS5, no API key,
offline). Dense retrieval is a later swap behind the same schema; the chunk
rows do not change.

`kb/scope.json` separates the lake from the corpus. Every fetched document stays
on disk and in the manifest; the chunk stage skips documents that are the wrong
subject (a steam ejector filed as a fuel injector) or outside the v1 powertrain
(diesel, hybrid, 4WD). Deleting a row re-includes a document; the lake is never
destroyed to make a number look better.

Final review: `reports/PM_REVIEW.md`.

## Run it

```bash
python3 pipeline/01_discover.py     # ~2 min, writes kb/candidates.jsonl
python3 pipeline/01b_filter.py      # relevance gate
python3 pipeline/02_harvest.py      # resumable, ~5 min for 200 docs
python3 pipeline/03_chunk.py
python3 pipeline/04_index.py --build
python3 pipeline/05_review.py
python3 pipeline/04_index.py "why does the engine knock"
```

Every stage is idempotent. The manifest is append-only; re-running harvest
skips document keys already present.

## Known limits (v1)

Measured, not estimated — see `reports/kb_review.json`:

| Axis | Grade | What it means |
|---|---|---|
| Coverage | **B (72.0)** | 11 of 12 systems have the prose and diagrams to answer part questions. Wheels/tyres and fuel/air are thinnest. |
| Corroboration | **D (39.3)** | 98% of prose is one publisher. Nothing in the corpus cross-checks anything else. |
| Global | **D** | Weakest-link rule. An earlier version used `min("B","D")`, which returns "B" lexicographically and published a false global B. Fixed; the true grade is D. |

- English only.
- Wikipedia supplies 215 of 219 articles. That is one voice, not a consensus.
- The only independent source is TM 9-8000, a 1985 U.S. Army manual, OCR'd.
  It is public domain and covers parts at part level, but it predates modern
  electronics and its text layer is noisy (11.5% of lines garbled; noisy chunks
  are dropped at 5% junk-character density).
- Diagrams are community-licensed and uneven: 28 total, several carry non-English
  labels (Polish cooling, German exhaust, Spanish air-conditioning) and need
  redrawing for the app.
- Wikipedia is written for general readers; it is not a service manual and
  carries no torque figures, clearances, or diagnostic procedures.
