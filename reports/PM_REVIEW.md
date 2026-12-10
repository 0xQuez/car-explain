# PM review — car-explain knowledge base v1

Date: 2026-11-19
Vehicle: front-engine, front-drive petrol sedan (2020 Toyota Corolla class)
Prepared by: project manager agent, with producer verification and a categorisation audit.

---

## Verdict

**DO NOT SHIP AS-IS. SHIP ONLY AS A CONCEPT-EXPLAINER.**

The corpus is licence-clean and faithfully copied. It is not yet trustworthy as a
source of fact about a specific car, and its measurement layer was broken until
this review.

---

## 1. Numbers that reproduce

| Metric | Value | Command |
|---|---|---|
| Documents on disk | 247 (219 articles, 28 diagrams) | `wc -l kb/manifest.jsonl` |
| In-scope documents chunked | 202 | `03_chunk.py` (17 excluded by `kb/scope.json`) |
| Words | 760,240 | `05_review.py` |
| Chunks | 3,610, avg 1,101 chars | `03_chunk.py` |
| Index | SQLite FTS5 / BM25, 3,610 rows | `04_index.py --build` |
| Integrity violations | 0 (all SHA-256 verify, no orphan chunks) | `05_review.py` |
| Thin-source warnings | 20 | `05_review.py` |

Integrity checks pass. They prove the bytes match what was fetched. They do not
prove the bytes are on-topic — the review found several that are not.

---

## 2. Source verification (independent)

| System | Source | Resolves | Licence | Content matches | Note |
|---|---|---|---|---|---|
| engine | Wikipedia, Internal combustion engine | 200 | CC BY-SA 4.0 | 11/11 sentences verbatim | best source in corpus |
| wheels-tires | Wikipedia, Tire | 200 | CC BY-SA 4.0 | 11/11 | deep and current |
| transmission | Wikipedia, Gear | 200 | CC BY-SA 4.0 | 10/10 | industrial gear theory more than car gearbox |
| body-safety | Wikipedia, Automotive lighting | 200 | CC BY-SA 4.0 | 4/4 | regulation and history, little diagnosis value |
| fuel-system | Wikipedia, **Injector** | 200 | CC BY-SA 4.0 | text matches, **wrong subject** | steam/water ejector pump, not a fuel injector |
| exhaust | Wikipedia, **Electro-galvanic oxygen sensor** | 200 | CC BY-SA 4.0 | text matches, **wrong subject** | dissolved-oxygen probe, not a lambda sensor |
| body-safety | Wikipedia, Air conditioning | 200 | CC BY-SA 4.0 | 6 of 100 chunks mention a car | building HVAC |
| cooling | U.S. Army TM 9-8000 (1985) | 302 → archive.org | public domain (17 USC 105) | 15/15 verbatim | OCR columns interleave; 1985 hardware |
| fuel-system | DOE atv.shtml | 200 | public domain | exact sentences | **recorded title wrong**: page is "Where the Energy Goes: Gasoline Vehicles" |
| brakes | Commons, Hydraylic disc brake diagram | 200 | public domain | n/a | clean |

Accepted: the four wrong-subject documents are real failures, not agent noise.
They are now excluded in `kb/scope.json` and no longer chunked.

---

## 3. Bugs found and fixed during this review

| Bug | Impact before fix | Fix | Verified |
|---|---|---|---|
| `min("B","D")` used for the headline grade | every global grade wrong; global read **B** when it should be **D** | rank-based `weakest()` | global now **D** |
| alias `"CAN"` matched the English word *can* | 1,430 chunks tagged CAN bus, 4 genuine | blocked generic aliases | 1,430 → **3**, all genuine |
| generic aliases (`rotor`, `offset`, `runner`, `boot`, `relay`, `compressor`) | ~300 chunks tagged with the wrong part | blocked at the alias table | re-tagged |
| fixed 200-char overlap restart | 713 chunks began mid-word | resume on sentence boundary | 713 → **129** |
| Commons thumbnails named with query strings, no extension | 16 unservable image files | strip query, sniff magic bytes, rename | 28 files renamed, 0 missing |
| `_djvu.txt` guessed filename for the Army manual | 404 on first ingest | read archive.org metadata file list | ingested |
| OCR junk and front matter | distribution lists, change sheets, Cyrillic glyphs in index | 5% junk-char gate + boilerplate filter | 117 chunks dropped |
| wrong-subject / out-of-scope documents | ~25% of index off-vehicle | `kb/scope.json`, 17 documents excluded | 4,073 → 3,610 chunks |

---

## 4. Confidence score (corrected)

Coverage measures whether the corpus can explain a part. Corroboration measures
whether anything independently agrees. The headline is the weaker of the two.

| System | Coverage | Corroboration | Headline | One-line justification |
|---|---|---|---|---|
| Engine | B 75.0 | D 36.2 | **D** | core ICE mechanics solid; valvetrain thin; engine mount absent |
| Fuel & air | B 66.9 | D 36.7 | **D** | injection and GDI real; no diagram; injector internals thin |
| Ignition | B 71.2 | D 20.0 | **D** | one publisher only; ECU coverage thin |
| Cooling & lube | B 71.3 | D 37.8 | **D** | thermostat now explained; water pump still thin |
| Exhaust | B 73.9 | C 55.9 | **C** | catalytic converter strong, second source present |
| Transmission | B 75.8 | C 55.9 | **C** | deep, but manual/DCT-heavy; CVT thin |
| Drivetrain | B 72.8 | D 37.5 | **D** | half shaft thin; driveshaft/CV adequate |
| Suspension & steering | A 81.5 | D 36.8 | **D** | best coverage in the corpus; still single-publisher |
| Brakes | B 75.7 | D 38.3 | **D** | disc and ABS adequate; booster thin; no specs |
| Electrical | C 62.6 | C 58.3 | **C** | thinnest system; fuse box and starter thin |
| Body & safety | B 66.8 | D 37.6 | **D** | airbag/seatbelt/crumple good; unibody and HVAC thin |
| Wheels & tyres | B 69.9 | D 20.0 | **D** | tire and TPMS real; rim thin |
| **Global** | **B 72.0** | **D 39.3** | **D** | 98% of prose is Wikipedia |

---

## 5. Top five risks for the app

1. **Legacy hardware presented as current.** The taxonomy still exposes
   "Distributor" and "Turbocharger" on a car that has neither. The corpus
   supplies points, condenser, carburettor and magneto text. A user who clicks
   Ignition is told to check a part the car does not have.
2. **Keyword tagging produces fluent wrong answers.** "CAN bus" was the worst
   case; it is fixed. The remaining risk is subtler: a passing mention ranks
   alongside an explanation, so the agent can cite a sentence that does not
   define the part.
3. **No service data, ever.** Wikipedia carries no torque figures, capacities,
   clearances or firing orders. Asked for one, an LLM will invent a number.
   This must be a hard refusal path, not a prompt hint.
4. **35% of chunks carry no component tag.** Click-driven retrieval depends on
   that tag. Those chunks are reachable only by system filter.
5. **Attribution exposure.** CC BY-SA 4.0 prose and CC BY-SA/CC BY diagrams
   require per-item attribution and share-alike. The app must render the stored
   attribution string, and the app's own explanatory text must not be presented
   as CC BY-SA.

---

## 6. What to fix before app scoping

1. **Reconcile the taxonomy to the actual vehicle** (high value, low cost):
   remove distributor, turbo, prop shaft, LSD; add engine mount, serpentine
   belt, timing chain, fuel filter, PCV, brake caliper, wheel hub, lighting,
   tie rod, ball joint, coolant hose.
2. **Improve component tagging** so click-driven retrieval has recall. Current
   alias sets miss "drive axle", "coilover", "ring gear", "tyre", "ECM".
3. **Decide the specification question.** Either license a service source
   (Toyota TIS, ALLDATA, Mitchell1) or constrain the agent to concept-level
   explanation with an explicit refusal.
4. **Add a second independent publisher per system.** This is the only way the
   corroboration grade moves off D. Candidates: OpenStax, DOE/EPA, NHTSA,
   NASA Glenn, public-domain mechanic textbooks.
5. **Rebuild the "explained" metric** with a definition test (definition
   sentence + function + failure mode), not "≥3 chunks mention it". It currently
   passes steering rack falsely and fails gearbox falsely.
6. **Redraw the diagrams with English labels** before they reach the 3D view.

---

## 7. What the corpus is good for today

- Explaining *what a part is and roughly how it works*, in general terms, for
  all twelve systems, with a citable heading path.
- Grounding the 3D interaction: every clickable component either has prose or is
  listed as thin, which is a workable content backlog.
- It is not good for model-specific procedure, specification, or diagnosis.
