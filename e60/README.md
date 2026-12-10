# E60 M5 research folder

Research on the 2010 BMW M5 (E60) and its S85 V10. This folder is **reference material only**. Nothing here is loaded by the app or the RAG index yet.

## Why it exists

The showroom renders an E60 body but the knowledge base explains cars in general. That mismatch is visible to a user: they look at a V10 sedan and read a paragraph about engines in general. This folder is the groundwork for a version of the site that answers about *this* car.

## What is inside

| Path | Content |
|---|---|
| `specs.md` | engine, transmission and chassis numbers, each tied to a source |
| `known-issues.md` | the five expensive failures, with symptom and mechanism |
| `maintenance.md` | fluids, capacities and break-in rules taken from the owner's manual |
| `SOURCES.md` | every source, its type, and what it is safe to use for |
| `sources.json` | the same list, machine-readable, ready for ingestion |
| `manuals/` | BMW owner's manual, 2006 US edition (231 pages) |
| `notes/manual.txt` | full text of that manual, extracted for searching |

## Provenance rules

1. A number goes in `specs.md` only if a source states it. The source tag sits on the same line.
2. Where two sources disagree, both values are listed and the disagreement is named. The S85 output is the classic case: 500 hp and 507 hp are the same 373 kW quoted at different rounding.
3. Community figures (cost, replacement mileage) are labelled as community figures. They are not manufacturer statements.
4. Do not copy text from forums into the app. Use them to establish what fails and when, then write the explanation.

## Status

- Manual downloaded and text-extracted: yes.
- Specs verified against two sources each: yes.
- Built into the RAG index: **no**. That is a separate decision, because the current eval set is written about general car systems, not about the E60.

## Next step if this becomes a product

Re-scope the taxonomy from general systems to E60 systems, author panels per part with E60-specific values, and rebuild the eval set from the manual. The pipeline already supports it: `pipeline/taxonomy.json` plus `pipeline/38_comprehensive.py`.
